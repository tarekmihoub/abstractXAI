"""Bridge between Python detection output and the SWI-Prolog knowledge base.

Design:
  - One `swipl` subprocess per query. No persistent state.
  - The runtime facts are written to a fresh file before each query.
  - `traffic_light.pl` (user-authored rules) and `traffic_light_closures.pl`
    (negation-as-failure completions) are concatenated, then passed through
    `add_exp.process_prolog_file` to inject `add_explanation/3` calls, then
    post-processed to fix a parsing quirk and strip pre-rule ground facts.
  - After querying `recommendation(X)`, the bridge also harvests every
    `why_*` predicate the add-explanation hooks asserted. This gives a
    full derivation graph that `trace.py` walks to build the multi-level
    abstraction tree.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import PROJECT_ROOT

log = logging.getLogger(__name__)


RULES_HEADER = "% auto-generated — do not edit; regenerated at every run\n"


@dataclass
class PrologResult:
    recommendation: str
    why_atoms: list[str] = field(default_factory=list)
    why_graph: dict[str, list[list[str]]] = field(default_factory=dict)
    raw_stdout: str = ""
    raw_stderr: str = ""


class PrologBridge:
    def __init__(
        self,
        swipl_exe: str,
        base_rules: Path,
        expanded_rules: Path,
        predicates_file: Path,
        runtime_facts: Path,
        closures_file: Path | None = None,
    ):
        self.swipl_exe = swipl_exe
        self.base_rules = Path(base_rules)
        self.expanded_rules = Path(expanded_rules)
        self.predicates_file = Path(predicates_file)
        self.runtime_facts = Path(runtime_facts)
        self.closures_file = Path(closures_file) if closures_file else None
        self.cleaned_rules = self.expanded_rules.with_name(
            self.expanded_rules.stem + "_clean.pl"
        )
        self._verify()

    def _verify(self) -> None:
        exe = shutil.which(self.swipl_exe) or self.swipl_exe
        if not Path(exe).exists():
            raise FileNotFoundError(
                f"swipl executable not found at {self.swipl_exe!r}. "
                "Configure paths.swipl_executable in config.yaml."
            )

    # ---- regeneration ---------------------------------------------------

    def regenerate_expanded_rules(self) -> None:
        """Regenerate the explanation-augmented Prolog file and clean it.

        Reuses the existing `add_exp.process_prolog_file` function. If a
        closures file is configured, its content is concatenated onto the
        base rules first so `add_exp.py` injects `add_explanation` hooks
        into those rules too.
        """
        sys.path.insert(0, str(PROJECT_ROOT))
        try:
            from add_exp import process_prolog_file  # type: ignore
        finally:
            sys.path.remove(str(PROJECT_ROOT))

        combined = self.base_rules.read_text(encoding="utf-8")
        if self.closures_file and self.closures_file.exists():
            combined += (
                "\n\n% ---- appended from traffic_light_closures.pl ----\n\n"
                + self.closures_file.read_text(encoding="utf-8")
            )
        merged_src = self.base_rules.with_name("_merged_source.pl")
        merged_src.write_text(combined, encoding="utf-8")
        try:
            process_prolog_file(str(merged_src), str(self.expanded_rules))
        finally:
            try:
                merged_src.unlink()
            except OSError:
                pass

        text = self.expanded_rules.read_text(encoding="utf-8")

        # Two fixes needed on the add_exp.py output:
        #   1. Rule heads sometimes end up concatenated to the preceding fact
        #      or comment because add_exp.py's regex-replace eats a newline.
        #      SWI reads `.` without trailing layout as an operator, so we
        #      insert a newline between any `.` immediately followed by a
        #      lowercase letter.
        #   2. If the concatenation lands a rule onto a `%` comment line,
        #      the rule gets swallowed as comment text. Split such lines
        #      at the LAST `.` before `:-` so the comment prefix stays
        #      commented and the rule escapes onto its own line.
        fixed_lines: list[str] = []
        for line in text.splitlines():
            stripped = line.lstrip()
            is_comment = stripped.startswith("%")
            if is_comment:
                if ":-" in line:
                    # Split at the last `.` before `:-` → everything up to
                    # and including that `.` stays as comment, rest becomes
                    # a new uncommented line carrying the rule.
                    colon_pos = line.find(":-")
                    last_dot = -1
                    for m in re.finditer(r"\.", line[:colon_pos]):
                        last_dot = m.start()
                    if last_dot >= 0:
                        fixed_lines.append(line[: last_dot + 1])
                        rest = line[last_dot + 1:]
                        # The rest may itself have its own embedded `.<letter>`
                        # concatenations; run the standard split on it.
                        rest = re.sub(r"\.([a-z_])", r".\n\1", rest)
                        fixed_lines.extend(rest.splitlines())
                        continue
                # Plain comment line without rule — leave alone.
                fixed_lines.append(line)
            else:
                fixed_lines.append(re.sub(r"\.([a-z_])", r".\n\1", line))
        text = "\n".join(fixed_lines)

        # Strip pre-rule ground facts — the runtime facts file supplies them.
        lines = text.splitlines(keepends=False)
        cleaned_lines: list[str] = []
        past_first_rule = False
        fact_re = re.compile(r"^[a-z_][\w]*\([^)]*\)\s*\.\s*$")
        for line in lines:
            if not past_first_rule:
                if ":-" in line:
                    past_first_rule = True
                    cleaned_lines.append(line)
                elif fact_re.match(line.strip()):
                    continue  # drop
                else:
                    cleaned_lines.append(line)  # keep comments, blanks
            else:
                cleaned_lines.append(line)

        cleaned_text = RULES_HEADER + "\n".join(cleaned_lines) + "\n"
        self.cleaned_rules.write_text(cleaned_text, encoding="utf-8")

    # ---- query ----------------------------------------------------------

    def write_runtime_facts(self, facts_text: str) -> None:
        self.runtime_facts.parent.mkdir(parents=True, exist_ok=True)
        header = "% runtime facts — regenerated per query\n"
        dyn_lines: list[str] = []
        for line in facts_text.splitlines():
            m = re.match(r"\s*([a-z_]\w*)\((.*?)\)\.\s*$", line)
            if m:
                dyn_lines.append(f":- dynamic({m.group(1)}/1).")
        body = header + "\n".join(dyn_lines) + "\n" + facts_text
        self.runtime_facts.write_text(body, encoding="utf-8")

    def query(self, facts_text: str) -> PrologResult:
        self.write_runtime_facts(facts_text)
        if not self.cleaned_rules.exists():
            self.regenerate_expanded_rules()

        # The goal:
        #   1. Prove recommendation(R) — this causes every subordinate rule
        #      in the derivation chain to call add_explanation/3, asserting
        #      a why_<predicate>_<value>/1 clause for each.
        #   2. After proving, enumerate every asserted why_* predicate and
        #      print its body list, one line per assertion.
        goal = (
            "(  recommendation(R) "
            "-> format('~N@@RECOMMENDATION:~w~n', [R]) "
            ";  format('~N@@RECOMMENDATION:none~n', []), R = none "
            "), "
            "forall( ( current_predicate(WhyPred/1), "
            "          atom_concat('why_', _, WhyPred), "
            "          Goal =.. [WhyPred, Body], "
            "          catch(call(Goal), _, fail) "
            "        ), "
            "        format('@@WHY:~w:~q~n', [WhyPred, Body]) "
            "), "
            "halt."
        )

        cmd = [
            self.swipl_exe,
            "-q",
            "-s", str(self.predicates_file),
            "-s", str(self.runtime_facts),
            "-s", str(self.cleaned_rules),
            "-g", goal,
            "-t", "halt(1)",
        ]
        log.debug("swipl cmd: %s", cmd)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )

        stdout = proc.stdout
        stderr = proc.stderr
        rec = "none"
        why_graph: dict[str, list[list[str]]] = {}
        for line in stdout.splitlines():
            if line.startswith("@@RECOMMENDATION:"):
                rec = line.split(":", 1)[1].strip()
            elif line.startswith("@@WHY:"):
                parsed = _parse_why_line(line[len("@@WHY:"):])
                if parsed:
                    pred_name, body = parsed
                    why_graph.setdefault(pred_name, []).append(body)

        top_why_key = f"why_recommendation_{rec}"
        top_bodies = why_graph.get(top_why_key, [])
        top_why_atoms = top_bodies[0] if top_bodies else []

        return PrologResult(
            recommendation=rec,
            why_atoms=top_why_atoms,
            why_graph=why_graph,
            raw_stdout=stdout,
            raw_stderr=stderr,
        )


# --- stdout parsing ---------------------------------------------------------

def _parse_why_line(raw: str) -> tuple[str, list[str]] | None:
    """Parse one `@@WHY:<pred>:<body>` line into (pred, condition_atoms).

    The body is a Prolog list `[_G123, 'cond1', 'cond2', ...]`. The first
    element (fresh unbound variable from the add_explanation call) is
    dropped; remaining quoted atoms become the conditions.
    """
    idx = raw.find(":")
    if idx < 0:
        return None
    pred_name = raw[:idx].strip()
    body_str = raw[idx + 1:].strip()
    if not body_str.startswith("[") or not body_str.endswith("]"):
        return None
    inner = body_str[1:-1].strip()
    if not inner:
        return pred_name, []
    items = [x.strip() for x in _split_top(inner)]
    conditions: list[str] = []
    for item in items:
        if item.startswith("_") or (item[:1].isupper() and not item[:1].islower()):
            # First-element unbound variable OR any Prolog-var-shaped atom.
            if item == items[0]:
                continue
        cond = item.strip()
        if cond.startswith("'") and cond.endswith("'"):
            cond = cond[1:-1]
        if cond:
            conditions.append(cond)
    return pred_name, conditions


def _split_top(s: str) -> list[str]:
    """Split by commas at paren/bracket depth zero."""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    in_quote = False
    for ch in s:
        if ch == "'" and (not buf or buf[-1] != "\\"):
            in_quote = not in_quote
            buf.append(ch)
        elif in_quote:
            buf.append(ch)
        elif ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf))
    return out


# ---- selftest ---------------------------------------------------------------

def _selftest() -> int:
    import json

    cfg_path = PROJECT_ROOT / "config.yaml"
    import yaml  # type: ignore

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    paths = cfg["paths"]
    bridge = PrologBridge(
        swipl_exe=paths["swipl_executable"],
        base_rules=PROJECT_ROOT / paths["prolog_base_rules"],
        expanded_rules=PROJECT_ROOT / paths["prolog_expanded_rules"],
        predicates_file=PROJECT_ROOT / paths["prolog_predicates"],
        runtime_facts=PROJECT_ROOT / paths["prolog_runtime_facts"],
        closures_file=PROJECT_ROOT / paths["prolog_closures"],
    )
    bridge.regenerate_expanded_rules()
    print("[selftest] regenerated cleaned rules at", bridge.cleaned_rules)

    BASE_FACTS = (
        "pedestrian_ahead(no).\npedestrian_to_the_left(no).\n"
        "pedestrian_to_the_right(no).\nbicycle_ahead(no).\n"
        "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
        "oncoming_vehicle(no).\n"
    )

    cases = [
        # STOP — red light
        ("traffic_light(red).\nintention(forward).\n" + BASE_FACTS, "stop"),
        # STOP — amber light
        ("traffic_light(amber).\nintention(forward).\n" + BASE_FACTS, "stop"),
        # GO — forward, all clear
        ("traffic_light(green).\nintention(forward).\n" + BASE_FACTS, "go"),
        # GO — right turn, all clear
        ("traffic_light(green).\nintention(right).\n" + BASE_FACTS, "go"),
        # GO — left turn, all clear
        ("traffic_light(green).\nintention(left).\n" + BASE_FACTS, "go"),
        # WAIT_THEN_GO — forward, pedestrian ahead
        (
            "traffic_light(green).\nintention(forward).\n"
            "pedestrian_ahead(yes).\npedestrian_to_the_left(no).\n"
            "pedestrian_to_the_right(no).\nbicycle_ahead(no).\n"
            "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
            "oncoming_vehicle(no).\n",
            "wait_then_go",
        ),
        # WAIT_THEN_GO — forward, bicycle ahead
        (
            "traffic_light(green).\nintention(forward).\n"
            "pedestrian_ahead(no).\npedestrian_to_the_left(no).\n"
            "pedestrian_to_the_right(no).\nbicycle_ahead(yes).\n"
            "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
            "oncoming_vehicle(no).\n",
            "wait_then_go",
        ),
        # WAIT_PROCEED_THEN_GO — right turn, pedestrian ahead, right clear
        (
            "traffic_light(green).\nintention(right).\n"
            "pedestrian_ahead(yes).\npedestrian_to_the_left(no).\n"
            "pedestrian_to_the_right(no).\nbicycle_ahead(no).\n"
            "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
            "oncoming_vehicle(no).\n",
            "wait_proceed_then_go",
        ),
        # WAIT_PROCEED_WAIT_THEN_GO — left turn, pedestrian ahead + oncoming
        (
            "traffic_light(green).\nintention(left).\n"
            "pedestrian_ahead(yes).\npedestrian_to_the_left(no).\n"
            "pedestrian_to_the_right(no).\nbicycle_ahead(no).\n"
            "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
            "oncoming_vehicle(yes).\n",
            "wait_proceed_wait_then_go",
        ),
        # WAIT_PROCEED_WAIT_THEN_GO — right turn, bike ahead + ped right
        (
            "traffic_light(green).\nintention(right).\n"
            "pedestrian_ahead(no).\npedestrian_to_the_left(no).\n"
            "pedestrian_to_the_right(yes).\nbicycle_ahead(yes).\n"
            "bicycle_to_the_left(no).\nbicycle_to_the_right(no).\n"
            "oncoming_vehicle(no).\n",
            "wait_proceed_wait_then_go",
        ),
    ]

    failures = 0
    for facts, expected in cases:
        res = bridge.query(facts)
        ok = res.recommendation == expected
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] expected={expected!r} got={res.recommendation!r} "
              f"why={res.why_atoms}")
        if not ok:
            print("  stdout:", res.raw_stdout)
            print("  stderr:", res.raw_stderr[:500])
            failures += 1
    print(json.dumps({"failures": failures, "total": len(cases)}))
    return 1 if failures else 0


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(_selftest())
    else:
        parser.print_help()

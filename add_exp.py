import re


def create_explanation_name(rule_head):
    """
    recommendation(go) -> recommendation_go
    speed_limit(high) -> speed_limit_high
    """
    match = re.match(r'(\w+)\((.*?)\)', rule_head.strip())
    if match:
        predicate = match.group(1)
        argument = match.group(2).strip()
        return f"{predicate}_{argument}"

    return rule_head.strip().replace("(", "_").replace(")", "")


def process_rule(rule_text):
    """
    Transform a Prolog rule by adding add_explanation(...)
    """

    rule_text = rule_text.strip()

    if ":-" not in rule_text:
        return rule_text

    # Split head and body
    head, body = rule_text.split(":-", 1)

    head = head.strip()
    body = body.strip()

    # Remove final period
    if body.endswith("."):
        body = body[:-1].strip()

    # Extract conditions
    conditions = [c.strip() for c in body.split(",")]

    # Build explanation identifier
    explanation_id = create_explanation_name(head)

    # Build explanation condition list
    cond_strings = ",".join(
        f"'{condition}'" for condition in conditions
    )

    explanation_line = (
        f"add_explanation(why,{explanation_id},"
        f"[Explanation,{cond_strings}])"
    )

    # Reconstruct body
    new_body = ",\n    ".join(conditions + [explanation_line])

    return f"{head} :-\n    {new_body}.\n\n"


def process_prolog_file(input_file, output_file):
    """
    Read Prolog file, modify all rules, and write output file.
    """

    with open(input_file, "r", encoding="utf-8") as f:
        content = f.read()

    # Match complete Prolog rules ending with a period
    rule_pattern = re.compile(
        r'[^.]+:-[\s\S]*?\.',
        re.MULTILINE
    )

    processed_rules = {}
    output_content = content

    for match in rule_pattern.finditer(content):
        original_rule = match.group(0)
        modified_rule = process_rule(original_rule)
        processed_rules[original_rule] = modified_rule

    for original, modified in processed_rules.items():
        output_content = output_content.replace(original, modified)

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(output_content)


# Example usage
if __name__ == "__main__":
    process_prolog_file(
        "prolg_code/traffic_light.pl",
        "prolg_code/traffic_light_with_explanationsX.pl"
    )

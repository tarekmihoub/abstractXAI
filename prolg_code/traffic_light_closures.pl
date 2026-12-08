% Logical closures for traffic_light base rules.
%
% The base file defines only the positive form of derived risk predicates
% (risk_ahead(yes), risk_turn_left(yes), risk_turn_right(yes)) and only
% the `no` branch of risk_changing_direction. These closures add the
% missing symmetric clauses via negation-as-failure so every rule in
% the base file can resolve under closed-world semantics.
%
% `not(X)` is used instead of `\+ X` to avoid the backslash being
% interpreted as an escape sequence inside the quoted condition atoms
% that add_exp.py injects into add_explanation/3 calls.

risk_ahead(no) :-
    \+ risk_ahead(yes).

risk_turn_left(no) :-
    \+ risk_turn_left(yes).

risk_turn_right(no) :-
    \+ risk_turn_right(yes).

risk_changing_direction(yes) :-
    intention(right),
    risk_turn_right(yes).

risk_changing_direction(yes) :-
    intention(left),
    risk_turn_left(yes).

traffic_light(green).
intention(left).
oncoming_vehicle(no).
pedestrian(no).


pedestrian_ahead(no).
pedestrian_to_the_left(no).
pedestrian_to_the_right(no).



bicycle_ahead(no).
bicycle_to_the_left(no).
bicycle_to_the_right(no).

risk_ahead(yes):-
    pedestrian_ahead(yes).
risk_ahead(yes):-
    bicycle_ahead(yes).

risk_turn_left(yes):-
    pedestrian_to_the_left(yes).
risk_turn_left(yes):-
    bicycle_to_the_left(yes).
risk_turn_left(yes):-
    oncoming_vehicle(yes).

risk_turn_right(yes):-
    pedestrian_to_the_right(yes).

risk_turn_right(yes):-
    bicycle_to_the_right(yes).


risk_changing_direction(no):-
    intention(right),
    risk_turn_right(no).
risk_changing_direction(no):-
    intention(left),
    risk_turn_left(no).

same_direction(yes):-
    intention(forward).
same_direction(no):-
    intention(left).
same_direction(no):-
    intention(right).



recommendation(stop) :-
    traffic_light(red).

recommendation(stop) :-
    traffic_light(amber).

recommendation(go) :-
    traffic_light(green),
    risk_ahead(no),
    same_direction(yes).



recommendation(go) :-
    risk_ahead(no),
    traffic_light(green),
    risk_changing_direction(no).

wait_for_forward(yes):-
    traffic_light(green),
    risk_ahead(yes).

recommendation(wait_then_go) :-
   wait_for_forward(yes),
   same_direction(yes).


recommendation(wait_proceed_then_go) :-
    wait_for_forward(yes),
    risk_changing_direction(no).

recommendation(wait_proceed_wait_then_go) :-
    wait_for_forward(yes),
    risk_changing_direction(yes).


traffic_light(green).
intention(left).
oncoming_vehicle(no).
pedestrian(no).


pedestrian_ahead(no).
pedestrian_to_the_left(no).
pedestrian_to_the_right(no).



bicycle_ahead(no).
bicycle_to_the_left(no).
bicycle_to_the_right(no).risk_ahead(yes) :-
    pedestrian_ahead(yes),
    add_explanation(why,risk_ahead_yes,[Explanation,'pedestrian_ahead(yes)']).

risk_ahead(yes) :-
    bicycle_ahead(yes),
    add_explanation(why,risk_ahead_yes,[Explanation,'bicycle_ahead(yes)']).

risk_turn_left(yes) :-
    pedestrian_to_the_left(yes),
    add_explanation(why,risk_turn_left_yes,[Explanation,'pedestrian_to_the_left(yes)']).

risk_turn_left(yes) :-
    bicycle_to_the_left(yes),
    add_explanation(why,risk_turn_left_yes,[Explanation,'bicycle_to_the_left(yes)']).

risk_turn_left(yes) :-
    oncoming_vehicle(yes),
    add_explanation(why,risk_turn_left_yes,[Explanation,'oncoming_vehicle(yes)']).

risk_turn_right(yes) :-
    pedestrian_to_the_right(yes),
    add_explanation(why,risk_turn_right_yes,[Explanation,'pedestrian_to_the_right(yes)']).

risk_turn_right(yes) :-
    bicycle_to_the_right(yes),
    add_explanation(why,risk_turn_right_yes,[Explanation,'bicycle_to_the_right(yes)']).

risk_changing_direction(no) :-
    intention(right),
    risk_turn_right(no),
    add_explanation(why,risk_changing_direction_no,[Explanation,'intention(right)','risk_turn_right(no)']).

risk_changing_direction(no) :-
    intention(left),
    risk_turn_left(no),
    add_explanation(why,risk_changing_direction_no,[Explanation,'intention(left)','risk_turn_left(no)']).

same_direction(yes) :-
    intention(forward),
    add_explanation(why,same_direction_yes,[Explanation,'intention(forward)']).

same_direction(no) :-
    intention(left),
    add_explanation(why,same_direction_no,[Explanation,'intention(left)']).

same_direction(no) :-
    intention(right),
    add_explanation(why,same_direction_no,[Explanation,'intention(right)']).

recommendation(stop) :-
    traffic_light(red),
    add_explanation(why,recommendation_stop,[Explanation,'traffic_light(red)']).

recommendation(stop) :-
    traffic_light(amber),
    add_explanation(why,recommendation_stop,[Explanation,'traffic_light(amber)']).

recommendation(go) :-
    traffic_light(green),
    risk_ahead(no),
    same_direction(yes),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','risk_ahead(no)','same_direction(yes)']).

recommendation(go) :-
    risk_ahead(no),
    traffic_light(green),
    risk_changing_direction(no),
    add_explanation(why,recommendation_go,[Explanation,'risk_ahead(no)','traffic_light(green)','risk_changing_direction(no)']).

wait_for_forward(yes) :-
    traffic_light(green),
    risk_ahead(yes),
    add_explanation(why,wait_for_forward_yes,[Explanation,'traffic_light(green)','risk_ahead(yes)']).

recommendation(wait_go) :-
    wait_for_forward(yes),
    same_direction(yes),
    add_explanation(why,recommendation_wait_go,[Explanation,'wait_for_forward(yes)','same_direction(yes)']).

recommendation(wait_proceed_go) :-
    wait_for_forward(yes),
    risk_changing_direction(no),
    add_explanation(why,recommendation_wait_proceed_go,[Explanation,'wait_for_forward(yes)','risk_changing_direction(no)']).

recommendation(wait_proceed_wait_then_go) :-
    wait_for_forward(yes),
    risk_changing_direction(yes),
    add_explanation(why,recommendation_wait_proceed_wait_then_go,[Explanation,'wait_for_forward(yes)','risk_changing_direction(yes)']).




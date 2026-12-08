traffic_light(green).
intention(left).
oncoming_vehicle(no).
pedestrian(no).
zebra_crossing(yes).recommendation(stop) :-
    traffic_light(red),
    add_explanation(why,recommendation_stop,[Explanation,'traffic_light(red)']).

recommendation(stop) :-
    traffic_light(amber),
    add_explanation(why,recommendation_stop,[Explanation,'traffic_light(amber)']).

recommendation(go) :-
    traffic_light(green),
    intention(straight),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(straight)']).

recommendation(go) :-
    traffic_light(green),
    intention(straight),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(straight)']).

recommendation(go) :-
    traffic_light(green),
    intention(right),
    not(zebra_crossing(yes)),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(right)','not(zebra_crossing(yes))']).

recommendation(go) :-
    traffic_light(green),
    intention(right),
    zebra_crossing(yes),
    pedestrian(no),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(right)','zebra_crossing(yes)','pedestrian(no)']).

recommendation(go) :-
    traffic_light(green),
    intention(left),
    oncoming_vehicle(no),
    not(zebra_crossing(yes)),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(left)','oncoming_vehicle(no)','not(zebra_crossing(yes))']).

recommendation(go) :-
    traffic_light(green),
    intention(left),
    oncoming_vehicle(no),
    zebra_crossing(yes),
    pedestrian(no),
    add_explanation(why,recommendation_go,[Explanation,'traffic_light(green)','intention(left)','oncoming_vehicle(no)','zebra_crossing(yes)','pedestrian(no)']).

recommendation(wait_for_pedestrians) :-
    traffic_light(green),
    intention(right),
    zebra_crossing(yes),
    pedestrian(yes),
    add_explanation(why,recommendation_wait_for_pedestrians,[Explanation,'traffic_light(green)','intention(right)','zebra_crossing(yes)','pedestrian(yes)']).

recommendation(wait_for_pedestrians) :-
    traffic_light(green),
    intention(left),
    zebra_crossing(yes),
    pedestrian(yes),
    add_explanation(why,recommendation_wait_for_pedestrians,[Explanation,'traffic_light(green)','intention(left)','zebra_crossing(yes)','pedestrian(yes)']).

recommendation(wait_for_oncoming_traffic) :-
    traffic_light(green),
    intention(left),
    oncoming_vehicle(yes),
    add_explanation(why,recommendation_wait_for_oncoming_traffic,[Explanation,'traffic_light(green)','intention(left)','oncoming_vehicle(yes)']).




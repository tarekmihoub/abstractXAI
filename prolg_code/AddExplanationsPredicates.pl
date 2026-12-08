#:- dynamic(not_/1).  % Still declare the base predicate as dynamic

% Main predicate that accepts variable number of arguments
add_explanation(Question,Predicate_name,Reasons):-
    is_list(Reasons),  % Ensure Args is a list
    % Convert X to atom if it isn't already
    (atom(Predicate_name) -> Name = Predicate_name ; term_to_atom(Predicate_name, Name)),
    atom_concat(Question,'_',Question1),
    atom_concat(Question1, Name, PredName),
    create_or_assert_predicate(PredName, Reasons).

%#test(X, Args) :-
%#    is_list(Args),  % Ensure Args is a list
%#    % Convert X to atom if it isn't already
%#    (atom(X) -> Name = X ; term_to_atom(X, Name)),
%#    atom_concat('not_', Name, PredName),
%#    create_or_assert_predicate(PredName, Args).

% Helper predicate to handle the dynamic creation
%create_or_assert_predicate(PredName, Args) :-
%    % Create the term with all arguments
%    Term =.. [PredName | Args],
%    functor(Term, Name, Arity),

    % Check if predicate exists
%    (   current_predicate(Name/Arity)
%    ->  (   clause(Term, _)
%        ->  format('Warning: Clause ~w already exists~n', [Term])
%        ;   assertz(Term),
%            format('Added new clause to ~w/~w: ~w~n', [Name, Arity, Term])
%        )
%    ;   % Create new dynamic predicate with the right arity
%        dynamic_predicate_declaration(Name, Arity),
%        assertz(Term),
%        format('Created new predicate ~w/~w with clause ~w~n', [Name, Arity, Term])
%    ).

% Dynamically declare a predicate with given name and arity
%dynamic_predicate_declaration(Name, Arity) :-
%    length(Args, Arity),
%    Head =.. [Name | Args],
%    Functor =.. [Name, Arity],
%    RetractAll =.. [':-', 'dynamic', Functor],
%   assertz(RetractAll).

/*********************************
create_or_assert_predicate(PredName, ArgsList) :-
    % Wrap the arguments in a list if they're not already in one
    (is_list(ArgsList) -> Args = ArgsList ; Args = [ArgsList]),

    % Create the term with the list as single argument
    Term =.. [PredName, Args],
    functor(Term, Name, Arity),

    % Check if predicate exists
    (   current_predicate(Name/Arity)
    ->  (   clause(Term, _)
        ->  format('Warning: Clause ~w already exists~n', [Term])
        ;   assertz(Term)%,
            %format('Added new clause to ~w/~w: ~w~n', [Name, Arity, Term])
        )
    ;   % Create new dynamic predicate with the right arity
        dynamic_predicate_declaration(Name, Arity),
        assertz(Term) %,
        format('Created new predicate ~w/~w with clause ~w~n', [Name, Arity, Term])
    ).***********************************/
create_or_assert_predicate(PredName, ArgsList) :-
    % Wrap the arguments in a list if they're not already in one
    (is_list(ArgsList) -> Args = ArgsList ; Args = [ArgsList]),

    % Create the term with the list as single argument
    Term =.. [PredName, Args],
    functor(Term, Name, Arity),

    % Check if predicate exists
    (   current_predicate(Name/Arity)
    ->  (   clause(Term, _)
        ->  true
        ;   assertz(Term)
        )
    ;   % Create new dynamic predicate with the right arity
        dynamic_predicate_declaration(Name, Arity),
        assertz(Term)
    ).
% Dynamically declare a predicate with given name and arity
dynamic_predicate_declaration(Name, Arity) :-
    length(Args, Arity),
    Head =.. [Name | Args],
    Functor =.. [Name, Arity],
    DynamicDecl =.. [':-', dynamic, Functor],
    assertz(DynamicDecl).

delete_explanation(Question, Predicate_name,Reasons):-
is_list(Reasons),  % Ensure Args is a list
    % Convert X to atom if it isn't already
    (atom(Predicate_name) -> Name = Predicate_name ; term_to_atom(Predicate_name, Name)),
    atom_concat(Question,'_',Question1),
    atom_concat(Question1, Name, PredName),
    delete_predicate_if_exists(PredName,Reasons).
    
delete_predicate_if_exists(PredName, ArgsList) :-
    % Ensure ArgsList is a list (wrap single items if needed)
    (is_list(ArgsList) -> Args = ArgsList ; Args = [ArgsList]),

    % Create the term with list as single argument
    Term =.. [PredName, Args],
    functor(Term, Name, Arity),

    % Check if predicate exists
    (   predicate_exists(Term)
    ->  retract(Term),
        true % format('Deleted clause: ~w~n', [Term])
    ;   format('No matching clause found for ~w~n', [Term])
    ).

% Helper to check if predicate clause exists
predicate_exists(Term) :-
    functor(Term, Name, Arity),
    current_predicate(Name/Arity),
    clause(Term, _).

% Helper predicate to check if a predicate exists
%predicate_exists(Term) :-
%    functor(Term, Name, Arity),
%    current_predicate(Name/Arity), % Check if predicate exists
%    clause(Term, _). % Check if specific clause exists

list_predicate_clauses(PredName, Arity) :-
    functor(Term, PredName, Arity),
    findall(Term, clause(Term, _), Clauses),
    format('Clauses of ~w/~w: ~w~n', [PredName, Arity, Clauses]).
%list_why_predicates :-
%    setof(Pred,
%          (current_predicate(Pred),
%           functor(Pred, Name, _),
%           atom_prefix(Name, 'go')),
%          Predicates),
%    maplist(writeln, Predicates).

list_why_predicates_with_clauses :-
    current_predicate(Name/Arity),
    atom_prefix(Name, 'why'),
    format('~w/~w:~n', [Name, Arity]),
    functor(Head, Name, Arity),
    findall(Head, clause(Head, _), Clauses),
    maplist(writeln, Clauses),
    nl,
    fail.

list_why_predicates:-
    forall((current_predicate(Name/Arity),
            atom_prefix(Name, 'why')),
           format('~w/~w~n', [Name, Arity])).

%remove_why_predicates_safe :-
%    forall((current_predicate(Name/Arity),
%           atom_prefix(Name, 'why'),
%           predicate_property(Name/Arity, dynamic)),
%          (retractall(Name/Arity),
%           format('Retracted all clauses of ~w/~w~n', [Name, Arity]))).
           

%remove_why_predicates_safe :-
%    forall((current_predicate(Name/Arity),
%            atom_prefix(Name, 'why'),
%            predicate_property(Pred, dynamic),
%            functor(Pred, Name, Arity)),
%           (retractall(Pred),
%            format('Retracted all clauses of ~w/~w~n', [Name, Arity]))).

remove_why_predicates_safe :-
    forall((current_predicate(Name/Arity),
            atom_prefix(Name, 'why'),
            functor(Head, Name, Arity),
            predicate_property(Head, dynamic)),
           (retractall(Head),
            %abolish(Name, Arity),
            format('Retracted and abolished ~w/~w~n', [Name, Arity]))).

%list_predicates_with_clauses :-
%    setof(Name/Arity,
%          Head^Body^(
%              clause(Head, Body),
%              functor(Head, Name, Arity)
%          ),
%          Predicates),
%    forall(member(Name/Arity, Predicates),
%           format('~w/~w~n', [Name, Arity])).


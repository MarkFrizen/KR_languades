%% tests.pl — тесты целостности базы знаний (plunit)
%%
%% Запуск из каталога prolog:
%%   swipl -g run_tests -t halt tests.pl
%%
%% Проверяется ссылочная целостность фактов knowledge.pl, допустимые значения
%% перечислимых полей и «основность» (groundness) фактов: незакавыченный
%% идентификатор с заглавной буквы Prolog молча превращает в переменную,
%% поэтому такие ошибки должны ловиться тестами, а не отладкой.

:- use_module(library(plunit)).

:- use_module(library(lists)).

:- consult('knowledge.pl').

:- consult('rules.pl').

:- consult('explain.pl').

% Тест r8 временно расширяет таблицу причин побочных эффектов. Чтобы
% assertz/retractall не нарушали целостность knowledge.pl, causes/2
% объявляется динамическим только в тестовом файле. Исходный файл
% knowledge.pl при этом не изменяется.
:- dynamic causes/2.

% Раздел 4: тесты indirect_effect/3 временно расширяют граф
% «ингибирование/метаболизм» локальными фактами. Как и causes/2 выше,
% предикаты объявляются динамическими только в тестовом файле;
% knowledge.pl не изменяется.
:- dynamic inhibits/2.
:- dynamic metabolized_by/2.

% ---------------------------------------------------------------------------
% Вспомогательные предикаты
% ---------------------------------------------------------------------------

%% must_be_empty(+Метка, +СписокНарушений)
%  Успех, если список пуст; иначе печатает все нарушения и падает,
%  чтобы plunit показал их в отчёте.
must_be_empty(Label, Problems) :-
    (   Problems == []
    ->  true
    ;   forall(member(Problem, Problems),
               format("~nНАРУШЕНИЕ ЦЕЛОСТНОСТИ (~w): ~q~n", [Label, Problem])),
        fail
    ).

valid_severity(Severity) :-
    memberchk(Severity, [minor, moderate, severe]).

valid_frequency(Frequency) :-
    memberchk(Frequency, [common, rare, occasional]).

%% Перечень всех фактовых предикатов базы знаний (Имя/Арность, Метка).
fact_predicate(active_ingredient/4, 'active_ingredient/4').
fact_predicate(drug/5, 'drug/5').
fact_predicate(disease/2, 'disease/2').
fact_predicate(side_effect/4, 'side_effect/4').
fact_predicate(interaction/5, 'interaction/5').
fact_predicate(contraindicated/3, 'contraindicated/3').
fact_predicate(min_age/2, 'min_age/2').
fact_predicate(enzyme/3, 'enzyme/3').
fact_predicate(metabolized_by/2, 'metabolized_by/2').
fact_predicate(inhibits/2, 'inhibits/2').
fact_predicate(acts_on/2, 'acts_on/2').
fact_predicate(causes/2, 'causes/2').
fact_predicate(food_interaction/4, 'food_interaction/4').

%% Позиции аргументов, где обязан стоять атом-идентификатор.
identifier_position(active_ingredient/4, 1).
identifier_position(drug/5, 1).
identifier_position(disease/2, 1).
identifier_position(side_effect/4, 1).
identifier_position(enzyme/3, 1).
identifier_position(interaction/5, 1).
identifier_position(interaction/5, 2).
identifier_position(contraindicated/3, 1).
identifier_position(contraindicated/3, 2).
identifier_position(metabolized_by/2, 1).
identifier_position(metabolized_by/2, 2).
identifier_position(inhibits/2, 1).
identifier_position(inhibits/2, 2).
identifier_position(acts_on/2, 1).
identifier_position(acts_on/2, 2).
identifier_position(causes/2, 1).
identifier_position(causes/2, 2).
identifier_position(food_interaction/4, 1).
identifier_position(min_age/2, 1).

% ---------------------------------------------------------------------------
% Тесты
% ---------------------------------------------------------------------------

:- begin_tests(integrity).

% Все препараты ссылаются на существующее действующее вещество.
test(drug_refers_to_known_ingredient) :-
    findall(Id-Ing,
            ( drug(Id, _, Ing, _, _),
              \+ active_ingredient(Ing, _, _, _)
            ),
            Bad),
    must_be_empty('drug/5 -> active_ingredient/4', Bad).

% Оба участника взаимодействия — известные действующие вещества.
test(interaction_refers_to_known_ingredients) :-
    findall(A-B,
            ( interaction(A, B, _, _, _),
              ( \+ active_ingredient(A, _, _, _)
              ; \+ active_ingredient(B, _, _, _)
              )
            ),
            Bad),
    must_be_empty('interaction/5 -> active_ingredient/4', Bad).

% Противопоказания ссылаются на известное вещество и известный код МКБ.
test(contraindication_refers_to_known_entities) :-
    findall(Ing-Code,
            ( contraindicated(Ing, Code, _),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ disease(Code, _)
              )
            ),
            Bad),
    must_be_empty('contraindicated/3 -> active_ingredient/4, disease/2', Bad).

% Тип противопоказания — только absolute или relative.
test(contraindication_type_valid) :-
    findall(Ing-Code-Type,
            ( contraindicated(Ing, Code, Type),
              \+ memberchk(Type, [absolute, relative])
            ),
            Bad),
    must_be_empty('contraindicated/3: тип ∈ {absolute, relative}', Bad).

% Тип взаимодействия — только pharmacodynamic или pharmacokinetic.
test(interaction_type_valid) :-
    findall(A-B-Type,
            ( interaction(A, B, Type, _, _),
              \+ memberchk(Type, [pharmacodynamic, pharmacokinetic])
            ),
            Bad),
    must_be_empty('interaction/5: тип ∈ {pharmacodynamic, pharmacokinetic}', Bad).

% Метаболизм ссылается на известное вещество и известный фермент.
test(metabolized_by_refers_to_known_entities) :-
    findall(Ing-Enz,
            ( metabolized_by(Ing, Enz),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ enzyme(Enz, _, _)
              )
            ),
            Bad),
    must_be_empty('metabolized_by/2 -> active_ingredient/4, enzyme/3', Bad).

% Ингибирование ссылается на известное вещество и известный фермент.
test(inhibits_refers_to_known_entities) :-
    findall(Ing-Enz,
            ( inhibits(Ing, Enz),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ enzyme(Enz, _, _)
              )
            ),
            Bad),
    must_be_empty('inhibits/2 -> active_ingredient/4, enzyme/3', Bad).

% Точки приложения ссылаются на известное вещество и известную мишень.
test(acts_on_refers_to_known_entities) :-
    findall(Ing-Target,
            ( acts_on(Ing, Target),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ enzyme(Target, _, _)
              )
            ),
            Bad),
    must_be_empty('acts_on/2 -> active_ingredient/4, enzyme/3', Bad).

% Мишень acts_on обязана иметь вид enzyme/3 с Kind = target.
test(acts_on_target_kind) :-
    findall(Ing-Target-Kind,
            ( acts_on(Ing, Target),
              enzyme(Target, _, Kind),
              Kind \== target
            ),
            Bad),
    must_be_empty('acts_on/2: Kind мишени = target', Bad).

% Вид фермента, мишени или транспортёра — только допустимые значения.
test(enzyme_kind_valid) :-
    findall(Id-Kind,
            ( enzyme(Id, _, Kind),
              \+ memberchk(Kind, [enzyme, target, transporter])
            ),
            Bad),
    must_be_empty('enzyme/3: Kind ∈ {enzyme, target, transporter}', Bad).

% Причины побочных эффектов ссылаются на известные сущности.
test(causes_refers_to_known_entities) :-
    findall(Ing-Se,
            ( causes(Ing, Se),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ side_effect(Se, _, _, _)
              )
            ),
            Bad),
    must_be_empty('causes/2 -> active_ingredient/4, side_effect/4', Bad).

% Пищевые взаимодействия ссылаются на известное вещество и известный продукт.
test(food_interaction_refers_to_known_ingredient) :-
    findall(Ing-Sub,
            ( food_interaction(Ing, Sub, _, _),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ memberchk(Sub, [alcohol, grapefruit, dairy])
              )
            ),
            Bad),
    must_be_empty('food_interaction/4 -> active_ingredient/4, substance ∈ {alcohol, grapefruit, dairy}', Bad).

% Возрастные ограничения заданы для известных веществ, возраст — целое число.
test(min_age_refers_to_known_ingredient) :-
    findall(Ing-Age,
            ( min_age(Ing, Age),
              ( \+ active_ingredient(Ing, _, _, _)
              ; \+ integer(Age)
              )
            ),
            Bad),
    must_be_empty('min_age/2 -> active_ingredient/4, Age целое', Bad).

% Все значения severity допустимы.
test(severity_values_valid) :-
    findall(interaction(A-B, Severity),
            ( interaction(A, B, _, Severity, _),
              \+ valid_severity(Severity)
            ),
            BadInteraction),
    findall(side_effect(Se, Severity),
            ( side_effect(Se, _, _, Severity),
              \+ valid_severity(Severity)
            ),
            BadSideEffect),
    findall(food_interaction(Ing, Sub, Severity),
            ( food_interaction(Ing, Sub, Severity, _),
              \+ valid_severity(Severity)
            ),
            BadFood),
    append([BadInteraction, BadSideEffect, BadFood], Bad),
    must_be_empty('severity ∈ {minor, moderate, severe}', Bad).

% Все значения frequency допустимы.
test(frequency_values_valid) :-
    findall(Se-Frequency,
            ( side_effect(Se, _, Frequency, _),
              \+ valid_frequency(Frequency)
            ),
            Bad),
    must_be_empty('side_effect/4: frequency ∈ {common, rare, occasional}', Bad).

% Идентификаторы препаратов уникальны (нет дублей drug/5 по Id).
test(no_duplicate_drug_ids) :-
    findall(Id, drug(Id, _, _, _, _), Ids),
    msort(Ids, Sorted),
    findall(Dup, ( append(_, [Dup, Dup | _], Sorted) ), Duplicates0),
    sort(Duplicates0, Duplicates),
    must_be_empty('drug/5: дубли по Id', Duplicates).

% Базовый набор идентификаторов сохраняется при расширении БЗ (интерфейс для задач 2+):
% исходные 17 Id обязаны присутствовать, новые могут добавляться.
test(drug_ids_fixed) :-
    findall(Id, drug(Id, _, _, _, _), Ids),
    msort(Ids, Sorted),
    Expected = ['D_amox', 'D_asp', 'D_cardio', 'D_clacid', 'D_digox', 'D_fluox',
                'D_ibu', 'D_insul', 'D_keto', 'D_metf', 'D_nurofen', 'D_para',
                'D_simva', 'D_siofor', 'D_tram', 'D_verap', 'D_warf'],
    (   ord_subset(Expected, Sorted)
    ->  true
    ;   format("~nПОТЕРЯНЫ ИДЕНТИФИКАТОРЫ ПРЕПАРАТОВ:~n  получено:  ~w~n  ожидалось (подмножество): ~w~n",
               [Sorted, Expected]),
        fail
    ).

% Все идентификаторы в позициях identifier_position/2 — атомы, не переменные.
test(identifiers_are_atoms) :-
    findall(Pred-Pos-Id,
            ( identifier_position(Pred, Pos),
              Pred = Name/Arity,
              functor(Head, Name, Arity),
              arg(Pos, Head, Id),
              clause(Head, true),
              \+ atom(Id)
            ),
            Bad),
    must_be_empty('идентификаторы должны быть атомами (закавычены)', Bad).

% Все факты основных предикатов не содержат свободных переменных.
test(facts_are_ground) :-
    findall(Label-Term,
            ( fact_predicate(Name/Arity, Label),
              functor(Head, Name, Arity),
              clause(Head, true),
              Term = Head
            ),
            Facts),
    findall(Label-Term, ( member(Label-Term, Facts), \+ ground(Term) ), Bad),
    must_be_empty('все факты должны быть ground', Bad).

% Датасет не пуст: каждый фактовый предикат содержит хотя бы одно решение.
test(dataset_not_empty) :-
    forall(fact_predicate(Name/Arity, Label),
           (   functor(Head, Name, Arity),
               \+ \+ Head
           ->  true
           ;   format("~nПУСТОЙ ПРЕДИКАТ: ~w~n", [Label]),
               fail
           )).

:- end_tests(integrity).

% ---------------------------------------------------------------------------

% ---------------------------------------------------------------------------
% Тесты правил вывода (rules.pl)
%
% plunit в SWI-Prolog 9.0.4 выполняет block-level setup/cleanup один раз на
% юнит, поэтому каждый тест дополнительно очищает свои динамические факты
% в начале тела (clear_patient/1). Отдельные PatientId на каждый тест
% исключают влияние соседних тестов; cleanup блока убирает факты после юнита.
% ---------------------------------------------------------------------------

%% clear_patient(+PatientId)
%  Удаляет все динамические факты пациента (setup/cleanup и начало тестов).
clear_patient(PatientId) :-
    retractall(patient_age(PatientId, _)),
    retractall(patient_disease(PatientId, _)),
    retractall(prescribed(PatientId, _)),
    retractall(consumes(PatientId, _)).

%% clear_caches/0
%  Удаляет оба динамических кэша прямого вывода: пары препаратов
%  cached_interaction/4 и косвенные цепочки веществ cached_indirect/3.
clear_caches :-
    retractall(cached_interaction(_, _, _, _)),
    retractall(cached_indirect(_, _, _)).

%% warnings_of(+PatientId, -Warnings)
warnings_of(PatientId, Warnings) :-
    findall(W, warning(PatientId, W), Warnings).

% plunit компилирует тело каждого теста в отдельный модуль (plunit_<юнит>),
% поэтому assertz/1 из тела теста попал бы в модуль юнита, а не в user, где
% rules.pl определяет динамические предикаты. Изменения фактов выполняются
% этими обёртками — они определены в user и работают с user:prescribed и т.д.
add_prescribed(PatientId, DrugId) :- assertz(prescribed(PatientId, DrugId)).
add_disease(PatientId, Code) :- assertz(patient_disease(PatientId, Code)).
add_age(PatientId, Age) :- assertz(patient_age(PatientId, Age)).
add_consumes(PatientId, Substance) :- assertz(consumes(PatientId, Substance)).
add_cause(Ingredient, Effect) :- assertz(causes(Ingredient, Effect)).
remove_cause(Ingredient, Effect) :- retractall(causes(Ingredient, Effect)).
add_inhibits(Ingredient, Enzyme) :- assertz(inhibits(Ingredient, Enzyme)).
add_metabolized_by(Ingredient, Enzyme) :- assertz(metabolized_by(Ingredient, Enzyme)).
remove_inhibits(Ingredient, Enzyme) :- retractall(inhibits(Ingredient, Enzyme)).
remove_metabolized_by(Ingredient, Enzyme) :- retractall(metabolized_by(Ingredient, Enzyme)).

%% chain_has_last_rule(+Chain, +RuleId)
%  Цепочка содержит не менее двух элементов и оканчивается правилом RuleId.
chain_has_last_rule(Chain, RuleId) :-
    once(( length(Chain, Length),
           Length >= 2,
           append(_, [rule(RuleId, Text)], Chain),
           atom(Text)
         )).

%% chain_has_fact(+Chain, +Fact)
%  В цепочке есть элемент fact(Fact) (Fact может содержать переменные).
chain_has_fact(Chain, Fact) :-
    once(memberchk(fact(Fact), Chain)).

% --- Обёртки ML-фактов (user): тела тестов выполняются в модуле plunit ---

set_ml_risk(PatientId, Probability, Severity) :-
    assertz(ml_risk(PatientId, Probability, Severity)).

set_ml_threshold(Threshold) :-
    assertz(ml_threshold(Threshold)).

clear_ml(PatientId) :-
    retractall(ml_risk(PatientId, _, _)).

clear_ml_thresholds :-
    retractall(ml_threshold(_)).

clear_hybrid(PatientId) :-
    clear_patient(PatientId),
    clear_ml(PatientId),
    clear_ml_thresholds.

% --- 1.2 r1: явное взаимодействие ------------------------------------------

:- begin_tests(r1_explicit_interaction,
               [setup(clear_patient(p_r1)), cleanup(clear_patient(p_r1))]).

% Варфарин + аспирин: r1 severe (взаимодействие) и r8 severe (суммация
% кровотечения: оба вещества вызывают SE01 'Кровотечение') в каноническом порядке.
test(warfarin_aspirin_single_severe_r1) :-
    clear_patient(p_r1),
    add_prescribed(p_r1, 'D_warf'),
    add_prescribed(p_r1, 'D_asp'),
    warnings_of(p_r1, Warnings),
    Warnings == [w(interaction, severe, 'D_asp', 'D_warf', r1),
                 w(side_effect, severe, 'D_asp', 'D_warf', r8)].

% Один препарат без ограничений — предупреждений о взаимодействиях нет.
test(one_drug_no_warnings) :-
    clear_patient(p_r1),
    add_prescribed(p_r1, 'D_warf'),
    warnings_of(p_r1, Warnings),
    Warnings == [].

% Пациент без назначений — пустой набор без ошибки.
test(no_prescriptions_empty) :-
    clear_patient(p_r1),
    warnings_of(p_r1, Warnings),
    Warnings == [].

% --- 1.3 r4: противопоказание ----------------------------------------------

:- begin_tests(r4_contraindication,
               [setup(clear_patient(p_r4)), cleanup(clear_patient(p_r4))]).

% Абсолютное противопоказание аспирина при язвенной болезни — severe.
test(aspirin_absolute_severe) :-
    clear_patient(p_r4),
    add_disease(p_r4, 'K25'),
    add_prescribed(p_r4, 'D_asp'),
    warnings_of(p_r4, Warnings),
    Warnings == [w(contraindication, severe, 'D_asp', 'K25', r4)].

% Относительное противопоказание ибупрофена при язвенной болезни — moderate.
test(ibuprofen_relative_moderate) :-
    clear_patient(p_r4),
    add_disease(p_r4, 'K25'),
    add_prescribed(p_r4, 'D_ibu'),
    warnings_of(p_r4, Warnings),
    Warnings == [w(contraindication, moderate, 'D_ibu', 'K25', r4)].

% --- 1.4 r5: возрастное ограничение ----------------------------------------

:- begin_tests(r5_min_age,
               [setup(clear_patient(p_r5)), cleanup(clear_patient(p_r5))]).

% 8 лет < min_age(aspirin, 12) — предупреждение r5 severe.
test(child_below_min_age_gets_r5) :-
    clear_patient(p_r5),
    add_age(p_r5, 8),
    add_prescribed(p_r5, 'D_asp'),
    warnings_of(p_r5, Warnings),
    Warnings == [w(age, severe, 'D_asp', 12, r5)].

:- begin_tests(r5_min_age_boundary,
               [setup(clear_patient(p_r5b)), cleanup(clear_patient(p_r5b))]).

% Ровно 12 лет — граница, предупреждения r5 нет.
test(exactly_min_age_no_r5) :-
    clear_patient(p_r5b),
    add_age(p_r5b, 12),
    add_prescribed(p_r5b, 'D_asp'),
    warnings_of(p_r5b, Warnings),
    Warnings == [].

% --- 1.5 r7: дублирование действующего вещества ----------------------------

:- begin_tests(r7_duplication,
               [setup(clear_patient(p_r7)), cleanup(clear_patient(p_r7))]).

% Аспирин и Кардиомагнил содержат одно вещество — одно предупреждение r7.
test(aspirin_and_kardiomagnil_duplication) :-
    clear_patient(p_r7),
    add_prescribed(p_r7, 'D_asp'),
    add_prescribed(p_r7, 'D_cardio'),
    warnings_of(p_r7, Warnings),
    Warnings == [w(duplication, moderate, 'D_asp', 'D_cardio', r7)].

% Один препарат с этим веществом — дублирования нет.
test(single_aspirin_no_duplication) :-
    clear_patient(p_r7),
    add_prescribed(p_r7, 'D_asp'),
    warnings_of(p_r7, Warnings),
    \+ memberchk(w(duplication, _, _, _, _), Warnings).

% --- 1.6: дедупликация и детерминированный порядок -------------------------

:- begin_tests(dedup_and_order,
               [setup(clear_patient(p_dedup)), cleanup(clear_patient(p_dedup))]).

% Флуоксетин + трамадол выводятся по r1 (явное взаимодействие), r2
% (ингибирование CYP2D6) и r8 (суммация серотонинового синдрома SE03).
% Пара взаимодействия выдаётся один раз (r1 побеждает r2), предупреждение
% о суммации побочного эффекта имеет другой Type и не дедуплицируется с ним.
test(pair_from_two_rules_emitted_once) :-
    clear_patient(p_dedup),
    add_prescribed(p_dedup, 'D_fluox'),
    add_prescribed(p_dedup, 'D_tram'),
    findall(Rule, warning_raw(p_dedup, w(interaction, _, _, _, Rule)), Rules),
    sort(Rules, [r1, r2]),
    warnings_of(p_dedup, Warnings),
    Warnings == [w(interaction, severe, 'D_fluox', 'D_tram', r1),
                 w(side_effect, severe, 'D_fluox', 'D_tram', r8)].

% Повторный вызов warning/2 даёт идентичный список (детерминизм).
test(order_is_deterministic) :-
    clear_patient(p_dedup),
    add_prescribed(p_dedup, 'D_fluox'),
    add_prescribed(p_dedup, 'D_tram'),
    warnings_of(p_dedup, First),
    warnings_of(p_dedup, Second),
    First == Second.

% --- 1.6: при равной паре побеждает более высокая серьёзность --------------

:- begin_tests(dedup_higher_severity,
               [setup(clear_patient(p_dedup2)),
                cleanup((remove_inhibits(ibuprofen, cyp2c9),
                         clear_patient(p_dedup2)))]).

% Варфарин + ибупрофен: r1 даёт moderate (interaction/5), а добавленный факт
% inhibits(ibuprofen, cyp2c9) при metabolized_by(warfarin, cyp2c9) даёт r2
% severe. Пара выдаётся один раз, побеждает более высокая серьёзность — r2.
test(higher_severity_wins_over_lower) :-
    clear_patient(p_dedup2),
    add_prescribed(p_dedup2, 'D_warf'),
    add_prescribed(p_dedup2, 'D_ibu'),
    add_inhibits(ibuprofen, cyp2c9),
    findall(Rule, warning_raw(p_dedup2, w(_, _, _, _, Rule)), Rules),
    sort(Rules, [r1, r2]),
    warnings_of(p_dedup2, Warnings),
    Warnings == [w(interaction, severe, 'D_ibu', 'D_warf', r2)],
    remove_inhibits(ibuprofen, cyp2c9).

:- begin_tests(warning_order,
               [setup(clear_patient(p_order)), cleanup(clear_patient(p_order))]).

% Сортировка: severe -> moderate, внутри moderate — по RuleId.
test(severity_descending_then_rule) :-
    clear_patient(p_order),
    add_prescribed(p_order, 'D_warf'),
    add_prescribed(p_order, 'D_asp'),
    add_prescribed(p_order, 'D_ibu'),
    warnings_of(p_order, Warnings),
    Warnings == [ w(interaction, severe, 'D_asp', 'D_warf', r1),
                  w(side_effect, severe, 'D_asp', 'D_warf', r8),
                  w(interaction, moderate, 'D_ibu', 'D_warf', r1),
                  w(interaction, moderate, 'D_asp', 'D_ibu', r3)
                ].

% --- 2.1 r2: ингибирование фермента ----------------------------------------

:- begin_tests(r2_enzyme_inhibition,
               [setup(clear_patient(p_r2)), cleanup(clear_patient(p_r2))]).

% Кетоконазол ингибирует CYP3A4, метаболизирующий симвастатин — severe.
test(ketoconazole_simvastatin_severe_r2) :-
    clear_patient(p_r2),
    add_prescribed(p_r2, 'D_keto'),
    add_prescribed(p_r2, 'D_simva'),
    warnings_of(p_r2, Warnings),
    Warnings == [w(interaction, severe, 'D_keto', 'D_simva', r2)].

% Механизм r2 упоминает ингибируемый фермент CYP3A4.
test(mechanism_mentions_cyp3a4) :-
    once(rule_mechanism(r2, 'D_keto', 'D_simva', Mechanism)),
    once(sub_atom(Mechanism, _, _, _, 'CYP3A4')).

% Выведенное взаимодействие доступно в derived_interaction/4.
test(derived_interaction_pharmacokinetic) :-
    once(derived_interaction('D_keto', 'D_simva', pharmacokinetic, severe)).

% Ингибитор без метаболизируемого препарата — r2 отсутствует.
test(inhibitor_without_substrate_no_r2) :-
    clear_patient(p_r2),
    add_prescribed(p_r2, 'D_keto'),
    add_prescribed(p_r2, 'D_metf'),
    warnings_of(p_r2, Warnings),
    \+ memberchk(w(_, _, _, _, r2), Warnings).

% --- 2.2 r3: общая точка приложения ----------------------------------------

:- begin_tests(r3_shared_target,
               [setup(clear_patient(p_r3)), cleanup(clear_patient(p_r3))]).

% Аспирин и ибупрофен действуют на COX-1 — умеренное взаимодействие r3.
test(aspirin_ibuprofen_moderate_r3) :-
    clear_patient(p_r3),
    add_prescribed(p_r3, 'D_asp'),
    add_prescribed(p_r3, 'D_ibu'),
    warnings_of(p_r3, Warnings),
    Warnings == [w(interaction, moderate, 'D_asp', 'D_ibu', r3)].

% Выведенное взаимодействие доступно в derived_interaction/4.
test(derived_interaction_pharmacodynamic) :-
    once(derived_interaction('D_asp', 'D_ibu', pharmacodynamic, moderate)).

% Пара без общей мишени — r3 отсутствует.
test(no_shared_target_no_r3) :-
    clear_patient(p_r3),
    add_prescribed(p_r3, 'D_asp'),
    add_prescribed(p_r3, 'D_para'),
    warnings_of(p_r3, Warnings),
    \+ memberchk(w(_, _, _, _, r3), Warnings).

% --- 2.3 r8: суммация побочных эффектов ------------------------------------

:- begin_tests(r8_side_effect,
               [setup(clear_patient(p_r8)),
                cleanup(( clear_patient(p_r8),
                          remove_cause(aspirin, 'SE01'),
                          remove_cause(metformin, 'SE04') ))]).

% Общий SE01 (кровотечение, severe) у варфарина и аспирина — r8 severe.
test(common_bleeding_severe_r8) :-
    clear_patient(p_r8),
    add_cause(aspirin, 'SE01'),
    add_prescribed(p_r8, 'D_warf'),
    add_prescribed(p_r8, 'D_asp'),
    warnings_of(p_r8, Warnings),
    Warnings == [ w(interaction, severe, 'D_asp', 'D_warf', r1),
                  w(side_effect, severe, 'D_asp', 'D_warf', r8)
                ].

% Серьёзность r8 берётся из side_effect/4: SE04 (гипогликемия) — moderate.
test(side_effect_severity_from_fact) :-
    clear_patient(p_r8),
    add_cause(metformin, 'SE04'),
    add_prescribed(p_r8, 'D_metf'),
    add_prescribed(p_r8, 'D_insul'),
    warnings_of(p_r8, Warnings),
    Warnings == [w(side_effect, moderate, 'D_insul', 'D_metf', r8)].

% Пара без общих побочных эффектов — r8 отсутствует.
test(no_common_side_effect_no_r8) :-
    clear_patient(p_r8),
    add_cause(aspirin, 'SE01'),
    add_prescribed(p_r8, 'D_asp'),
    add_prescribed(p_r8, 'D_para'),
    warnings_of(p_r8, Warnings),
    \+ memberchk(w(side_effect, _, _, _, _), Warnings).

% --- 3.1: эскалация серьёзности для пожилых --------------------------------

:- begin_tests(escalation_under_65,
               [setup(clear_patient(p_esc64)), cleanup(clear_patient(p_esc64))]).

% 64 года — moderate остаётся moderate.
test(warfarin_ibuprofen_stays_moderate) :-
    clear_patient(p_esc64),
    add_age(p_esc64, 64),
    add_prescribed(p_esc64, 'D_warf'),
    add_prescribed(p_esc64, 'D_ibu'),
    warnings_of(p_esc64, Warnings),
    Warnings == [w(interaction, moderate, 'D_ibu', 'D_warf', r1)].

:- begin_tests(escalation_at_65,
               [setup(clear_patient(p_esc65)), cleanup(clear_patient(p_esc65))]).

% Ровно 65 лет — moderate эскалируется до severe.
test(warfarin_ibuprofen_escalated_severe) :-
    clear_patient(p_esc65),
    add_age(p_esc65, 65),
    add_prescribed(p_esc65, 'D_warf'),
    add_prescribed(p_esc65, 'D_ibu'),
    warnings_of(p_esc65, Warnings),
    Warnings == [w(interaction, severe, 'D_ibu', 'D_warf', r1)].

% r4 не эскалируется даже при возрасте 65+.
test(contraindication_not_escalated) :-
    clear_patient(p_esc65),
    add_age(p_esc65, 65),
    add_disease(p_esc65, 'K25'),
    add_prescribed(p_esc65, 'D_ibu'),
    warnings_of(p_esc65, Warnings),
    Warnings == [w(contraindication, moderate, 'D_ibu', 'K25', r4)].

:- begin_tests(escalation_at_70,
               [setup(clear_patient(p_esc70)), cleanup(clear_patient(p_esc70))]).

% Сценарий 6.2: 70 лет — moderate эскалируется до severe.
test(warfarin_ibuprofen_70_escalated_severe) :-
    clear_patient(p_esc70),
    add_age(p_esc70, 70),
    add_prescribed(p_esc70, 'D_warf'),
    add_prescribed(p_esc70, 'D_ibu'),
    warnings_of(p_esc70, Warnings),
    Warnings == [w(interaction, severe, 'D_ibu', 'D_warf', r1)].

% --- 3.2 r9: пищевые взаимодействия ----------------------------------------

:- begin_tests(r9_food,
               [setup(clear_patient(p_r9)), cleanup(clear_patient(p_r9))]).

% Метформин и алкоголь — r9 severe из food_interaction/4.
test(metformin_alcohol_severe_r9) :-
    clear_patient(p_r9),
    add_prescribed(p_r9, 'D_metf'),
    add_consumes(p_r9, alcohol),
    warnings_of(p_r9, Warnings),
    Warnings == [w(food, severe, 'D_metf', alcohol, r9)].

% Симвастатин и грейпфрут — r9 moderate из food_interaction/4.
test(simvastatin_grapefruit_moderate_r9) :-
    clear_patient(p_r9),
    add_prescribed(p_r9, 'D_simva'),
    add_consumes(p_r9, grapefruit),
    warnings_of(p_r9, Warnings),
    Warnings == [w(food, moderate, 'D_simva', grapefruit, r9)].

% Без consumes/2 пищевого предупреждения нет.
test(no_consumes_no_r9) :-
    clear_patient(p_r9),
    add_prescribed(p_r9, 'D_metf'),
    warnings_of(p_r9, Warnings),
    \+ memberchk(w(food, _, _, _, _), Warnings).

% ---------------------------------------------------------------------------
% Тесты прямого вывода и рекурсии (раздел 4)
% ---------------------------------------------------------------------------

% --- 4.1 materialize/0: наполнение кэшей ------------------------------------

:- begin_tests(materialize_cache,
               [setup(( clear_patient(p_mat), clear_caches )),
                cleanup(( clear_patient(p_mat), clear_caches ))]).

% После materialize/0 в кэше препаратов есть выведенная пара кетоконазол +
% симвастатин с серьёзностью severe, механизм r2 упоминает фермент CYP3A4.
test(ketoconazole_simvastatin_cached) :-
    clear_patient(p_mat),
    add_prescribed(p_mat, 'D_keto'),
    add_prescribed(p_mat, 'D_simva'),
    materialize,
    once(cached_interaction('D_keto', 'D_simva', severe, Mechanism)),
    once(sub_atom(Mechanism, _, _, _, 'CYP3A4')).

% Косвенные цепочки (indirect_effect/3) попадают в отдельный кэш уровня
% веществ вместе со структурным путём влияния.
test(indirect_chain_cached) :-
    clear_patient(p_mat),
    materialize,
    once(cached_indirect(ketoconazole, simvastatin, Path)),
    Path == [ketoconazole, cyp3a4, simvastatin].

% cached_interaction/4 содержит только пары препаратов с серьёзностью из
% домена {minor, moderate, severe}: атома indirect там больше нет.
test(cached_interaction_severity_domain) :-
    clear_patient(p_mat),
    materialize,
    findall(A-B-Severity, cached_interaction(A, B, Severity, _), Cached),
    Cached \== [],
    forall(member(A-B-Severity, Cached),
           ( atom(A),
             atom(B),
             valid_severity(Severity),
             Severity \== indirect
           )),
    \+ cached_interaction(_, _, indirect, _).

% Пространства ключей разделены: пара веществ — в cached_indirect/3,
% пара препаратов — в cached_interaction/4.
test(cache_key_spaces_separated) :-
    clear_patient(p_mat),
    materialize,
    once(cached_indirect(ketoconazole, simvastatin, _)),
    once(cached_interaction('D_keto', 'D_simva', severe, _)),
    \+ cached_interaction(ketoconazole, _, _, _),
    \+ cached_interaction(_, simvastatin, _, _),
    \+ cached_indirect('D_keto', _, _),
    \+ cached_indirect(_, 'D_simva', _).

% Повторный materialize/0 не меняет число записей в обоих кэшах.
test(materialize_idempotent) :-
    clear_patient(p_mat),
    materialize,
    findall(A-B-S-M, cached_interaction(A, B, S, M), FirstInteractions),
    findall(A-B-P, cached_indirect(A, B, P), FirstIndirect),
    length(FirstInteractions, CountFirst),
    length(FirstIndirect, CountFirstIndirect),
    materialize,
    findall(A-B-S-M, cached_interaction(A, B, S, M), SecondInteractions),
    findall(A-B-P, cached_indirect(A, B, P), SecondIndirect),
    length(SecondInteractions, CountSecond),
    length(SecondIndirect, CountSecondIndirect),
    CountFirst =:= CountSecond,
    CountFirstIndirect =:= CountSecondIndirect,
    CountFirst > 0,
    CountFirstIndirect > 0.

% --- 4.2 indirect_effect/3: рекурсивная цепочка ----------------------------

% Локальные факты a/b/c и e1/e2 дают честную цепочку из трёх препаратов:
% в knowledge.pl таких цепочек нет (все пути длиной в один шаг), поэтому
% рекурсия проверяется на динамических фактах, объявленных в этом файле.
:- begin_tests(indirect_effect,
               [setup(( add_inhibits(a, e1),
                        add_metabolized_by(b, e1),
                        add_inhibits(b, e2),
                        add_metabolized_by(c, e2) )),
                cleanup(( remove_inhibits(a, e1),
                          remove_metabolized_by(b, e1),
                          remove_inhibits(b, e2),
                          remove_metabolized_by(c, e2) ))]).

% Базовый случай: один ферментный шаг.
test(one_step_chain) :-
    once(indirect_effect(a, b, Path)),
    Path == [a, e1, b].

% Рекурсивный шаг: a -> e1 -> b -> e2 -> c.
test(two_step_chain) :-
    once(indirect_effect(a, c, Path)),
    Path == [a, e1, b, e2, c].

% Других путей нет: повторяющихся узлов цепочка не содержит.
test(unique_path_without_repeats) :-
    findall(Path, indirect_effect(a, c, Path), Paths),
    Paths == [[a, e1, b, e2, c]].

% Замыкание препарата на самого себя не выводится.
test(no_self_effect) :-
    findall(Path, indirect_effect(a, a, Path), Paths),
    Paths == [].

% --- 4.3 предохранитель MaxDepth и цикл ------------------------------------

% Цикл x -> e1 -> y -> e2 -> x: запрос обязан завершиться.
:- begin_tests(indirect_cycle,
               [setup(( add_inhibits(x, e1),
                        add_metabolized_by(y, e1),
                        add_inhibits(y, e2),
                        add_metabolized_by(x, e2) )),
                cleanup(( remove_inhibits(x, e1),
                          remove_metabolized_by(y, e1),
                          remove_inhibits(y, e2),
                          remove_metabolized_by(x, e2) ))]).

test(cycle_terminates) :-
    call_with_time_limit(10, once(indirect_effect(x, y, Path))),
    Path == [x, e1, y].

% Возврат в начальный узел не выводится: x не влияет сам на себя.
test(cycle_does_not_derive_self) :-
    call_with_time_limit(10, findall(Path, indirect_effect(x, x, Path), Paths)),
    Paths == [].

% --- 4.3а запрет повторного шага по одному ферменту ------------------------

% g1 одновременно субстрат и ингибитор ge1; g2 тоже. Без защиты цепочка
% g1 -> ge1 -> g2 -> ge1 -> g3 выводится, хотя второй шаг по тому же ферменту
% ничего не добавляет.
:- begin_tests(indirect_enzyme_guard,
               [setup(( add_inhibits(g1, ge1),
                        add_metabolized_by(g1, ge1),
                        add_inhibits(g2, ge1),
                        add_metabolized_by(g2, ge1),
                        add_metabolized_by(g3, ge1) )),
                cleanup(( remove_inhibits(g1, ge1),
                          remove_metabolized_by(g1, ge1),
                          remove_inhibits(g2, ge1),
                          remove_metabolized_by(g2, ge1),
                          remove_metabolized_by(g3, ge1) ))]).

% Прямой путь сохранён.
test(direct_step_kept) :-
    once(indirect_effect(g1, g3, Path)),
    Path == [g1, ge1, g3].

% Пинг-понг по одному ферменту не выводится.
test(no_same_enzyme_ping_pong) :-
    findall(Path, indirect_effect(g1, g3, Path), Paths),
    \+ memberchk([g1, ge1, g2, ge1, g3], Paths).

% На реальных данных цепочка кетоконазол -> симвастатин не содержит двух
% подряд шагов по CYP3A4 (верапамил как субстрат-ингибитор не участвует).
test(real_data_no_repeated_enzyme) :-
    findall(Path, indirect_effect(ketoconazole, simvastatin, Path), Paths),
    \+ ( member(Path, Paths),
         append([_, E, _, E | _], _, Path) ).

% --- 4.3б предел длины цепочки --------------------------------------------

% Цепочка из четырёх ферментных шагов: d1 -> de1 -> d2 -> de2 -> d3 ->
% de3 -> d4 -> de4 -> d5. Выводиться должны только первые три шага.
:- begin_tests(indirect_depth_limit,
               [setup(( add_inhibits(d1, de1), add_metabolized_by(d2, de1),
                        add_inhibits(d2, de2), add_metabolized_by(d3, de2),
                        add_inhibits(d3, de3), add_metabolized_by(d4, de3),
                        add_inhibits(d4, de4), add_metabolized_by(d5, de4) )),
                cleanup(( remove_inhibits(d1, de1), remove_metabolized_by(d2, de1),
                          remove_inhibits(d2, de2), remove_metabolized_by(d3, de2),
                          remove_inhibits(d3, de3), remove_metabolized_by(d4, de3),
                          remove_inhibits(d4, de4), remove_metabolized_by(d5, de4) ))]).

test(three_step_chain_allowed) :-
    once(indirect_effect(d1, d4, Path)),
    Path == [d1, de1, d2, de2, d3, de3, d4].

test(four_step_chain_blocked) :-
    findall(Path, indirect_effect(d1, d5, Path), Paths),
    Paths == [].

% ---------------------------------------------------------------------------
% Тесты модуля объяснений (раздел 5)
% ---------------------------------------------------------------------------

% --- 5.1 explain_warning/3: цепочка вывода ---------------------------------

:- begin_tests(explain_chain,
               [setup(( clear_patient(p_ex_r1), clear_patient(p_ex_r2),
                        clear_patient(p_ex_r3), clear_patient(p_ex_r4),
                        clear_patient(p_ex_r5), clear_patient(p_ex_r7),
                        clear_patient(p_ex_r9) )),
                cleanup(( clear_patient(p_ex_r1), clear_patient(p_ex_r2),
                          clear_patient(p_ex_r3), clear_patient(p_ex_r4),
                          clear_patient(p_ex_r5), clear_patient(p_ex_r7),
                          clear_patient(p_ex_r9) ))]).

% r1: явное взаимодействие.
test(r1_chain) :-
    clear_patient(p_ex_r1),
    add_prescribed(p_ex_r1, 'D_warf'),
    add_prescribed(p_ex_r1, 'D_asp'),
    once(explain_warning(p_ex_r1,
                         w(interaction, severe, 'D_asp', 'D_warf', r1),
                         Chain)),
    chain_has_last_rule(Chain, r1),
    chain_has_fact(Chain, interaction(aspirin, warfarin, _, _, _)).

% r2: ингибирование фермента и метаболизм субстрата.
test(r2_chain) :-
    clear_patient(p_ex_r2),
    add_prescribed(p_ex_r2, 'D_keto'),
    add_prescribed(p_ex_r2, 'D_simva'),
    once(explain_warning(p_ex_r2,
                         w(interaction, severe, 'D_keto', 'D_simva', r2),
                         Chain)),
    chain_has_last_rule(Chain, r2),
    chain_has_fact(Chain, inhibits(ketoconazole, cyp3a4)),
    chain_has_fact(Chain, metabolized_by(simvastatin, cyp3a4)).

% r3: общая точка приложения.
test(r3_chain) :-
    clear_patient(p_ex_r3),
    add_prescribed(p_ex_r3, 'D_asp'),
    add_prescribed(p_ex_r3, 'D_ibu'),
    once(explain_warning(p_ex_r3,
                         w(interaction, moderate, 'D_asp', 'D_ibu', r3),
                         Chain)),
    chain_has_last_rule(Chain, r3),
    chain_has_fact(Chain, acts_on(aspirin, cox1)),
    chain_has_fact(Chain, acts_on(ibuprofen, cox1)).

% r4: противопоказание при заболевании.
test(r4_chain) :-
    clear_patient(p_ex_r4),
    add_disease(p_ex_r4, 'K25'),
    add_prescribed(p_ex_r4, 'D_asp'),
    once(explain_warning(p_ex_r4,
                         w(contraindication, severe, 'D_asp', 'K25', r4),
                         Chain)),
    chain_has_last_rule(Chain, r4),
    chain_has_fact(Chain, contraindicated(aspirin, 'K25', absolute)).

% r5: возрастное ограничение.
test(r5_chain) :-
    clear_patient(p_ex_r5),
    add_age(p_ex_r5, 8),
    add_prescribed(p_ex_r5, 'D_asp'),
    once(explain_warning(p_ex_r5, w(age, severe, 'D_asp', 12, r5), Chain)),
    chain_has_last_rule(Chain, r5),
    chain_has_fact(Chain, min_age(aspirin, 12)),
    chain_has_fact(Chain, patient_age(p_ex_r5, 8)).

% r7: дублирование действующего вещества.
test(r7_chain) :-
    clear_patient(p_ex_r7),
    add_prescribed(p_ex_r7, 'D_asp'),
    add_prescribed(p_ex_r7, 'D_cardio'),
    once(explain_warning(p_ex_r7,
                         w(duplication, moderate, 'D_asp', 'D_cardio', r7),
                         Chain)),
    chain_has_last_rule(Chain, r7),
    chain_has_fact(Chain, drug('D_asp', _, aspirin, _, _)),
    chain_has_fact(Chain, drug('D_cardio', _, aspirin, _, _)).

% r9: пищевое взаимодействие.
test(r9_chain) :-
    clear_patient(p_ex_r9),
    add_prescribed(p_ex_r9, 'D_metf'),
    add_consumes(p_ex_r9, alcohol),
    once(explain_warning(p_ex_r9,
                         w(food, severe, 'D_metf', alcohol, r9),
                         Chain)),
    chain_has_last_rule(Chain, r9),
    chain_has_fact(Chain, food_interaction(metformin, alcohol, _, _)).

% Любое выданное предупреждение имеет цепочку не короче двух элементов
% (сценарий «минимальная длина цепочки» для трёх разных типов).
test(any_warning_chain_has_at_least_two_elements) :-
    clear_patient(p_ex_min1),
    clear_patient(p_ex_min2),
    clear_patient(p_ex_min3),
    add_prescribed(p_ex_min1, 'D_warf'),
    add_prescribed(p_ex_min1, 'D_asp'),
    add_age(p_ex_min2, 8),
    add_prescribed(p_ex_min2, 'D_asp'),
    add_disease(p_ex_min3, 'K25'),
    add_prescribed(p_ex_min3, 'D_ibu'),
    forall(( member(Patient, [p_ex_min1, p_ex_min2, p_ex_min3]),
             warning(Patient, W) ),
           ( explain_warning(Patient, W, Chain),
             length(Chain, Length),
             Length >= 2 )),
    clear_patient(p_ex_min1),
    clear_patient(p_ex_min2),
    clear_patient(p_ex_min3).

% r8 требует временного факта causes/2 — отдельный блок.
:- begin_tests(explain_chain_r8,
               [setup(clear_patient(p_ex_r8)),
                cleanup(( clear_patient(p_ex_r8),
                          remove_cause(aspirin, 'SE01') ))]).

test(r8_chain) :-
    clear_patient(p_ex_r8),
    add_cause(aspirin, 'SE01'),
    add_prescribed(p_ex_r8, 'D_warf'),
    add_prescribed(p_ex_r8, 'D_asp'),
    once(explain_warning(p_ex_r8,
                         w(side_effect, severe, 'D_asp', 'D_warf', r8),
                         Chain)),
    chain_has_last_rule(Chain, r8),
    chain_has_fact(Chain, causes(aspirin, 'SE01')),
    chain_has_fact(Chain, causes(warfarin, 'SE01')).

% --- 5.2 explain_warning_text/3: текст на русском --------------------------

:- begin_tests(explain_text,
               [setup(( clear_patient(p_ex_t1), clear_patient(p_ex_t2),
                        clear_patient(p_ex_t5) )),
                cleanup(( clear_patient(p_ex_t1), clear_patient(p_ex_t2),
                          clear_patient(p_ex_t5) ))]).

% r1: названия обоих препаратов и причина взаимодействия.
test(r1_text) :-
    clear_patient(p_ex_t1),
    add_prescribed(p_ex_t1, 'D_warf'),
    add_prescribed(p_ex_t1, 'D_asp'),
    once(explain_warning_text(p_ex_t1,
                              w(interaction, severe, 'D_asp', 'D_warf', r1),
                              Text)),
    atom(Text),
    once(sub_atom(Text, _, _, _, 'Варфарин')),
    once(sub_atom(Text, _, _, _, 'Аспирин')),
    once(sub_atom(Text, _, _, _, 'угнетение свёртывания')).

% r2: названия препаратов и фермент.
test(r2_text) :-
    clear_patient(p_ex_t2),
    add_prescribed(p_ex_t2, 'D_keto'),
    add_prescribed(p_ex_t2, 'D_simva'),
    once(explain_warning_text(p_ex_t2,
                              w(interaction, severe, 'D_keto', 'D_simva', r2),
                              Text)),
    once(sub_atom(Text, _, _, _, 'Кетоконазол')),
    once(sub_atom(Text, _, _, _, 'Симвастатин')),
    once(sub_atom(Text, _, _, _, 'CYP3A4')).

% r5: минимальный допустимый и фактический возраст пациента.
test(r5_text_contains_ages) :-
    clear_patient(p_ex_t5),
    add_age(p_ex_t5, 8),
    add_prescribed(p_ex_t5, 'D_asp'),
    once(explain_warning_text(p_ex_t5, w(age, severe, 'D_asp', 12, r5), Text)),
    once(sub_atom(Text, _, _, _, '12')),
    once(sub_atom(Text, _, _, _, '8')).

% --- 5.3 explain_warning_tree/3: дерево доказательства ---------------------

:- begin_tests(explain_tree,
               [setup(( clear_patient(p_ex_tr2), clear_patient(p_ex_tr9) )),
                cleanup(( clear_patient(p_ex_tr2), clear_patient(p_ex_tr9) ))]).

% r2: корень помечен r2 и имеет ровно двух потомков-фактов.
% Шумовая ветка indirect_effect через верапамил исчезла после запрета
% повторного шага по одному ферменту (change add-benchmark-and-scenarios).
test(r2_root_with_two_fact_children) :-
    clear_patient(p_ex_tr2),
    add_prescribed(p_ex_tr2, 'D_keto'),
    add_prescribed(p_ex_tr2, 'D_simva'),
    once(explain_warning_tree(p_ex_tr2,
                              w(interaction, severe, 'D_keto', 'D_simva', r2),
                              Tree)),
    Tree = node(r2, _, Children),
    Children == [ fact(inhibits(ketoconazole, cyp3a4)),
                  fact(metabolized_by(simvastatin, cyp3a4)) ].

% r9: корень помечен r9, лист — факт пищевого взаимодействия.
test(r9_root_rule) :-
    clear_patient(p_ex_tr9),
    add_prescribed(p_ex_tr9, 'D_metf'),
    add_consumes(p_ex_tr9, alcohol),
    once(explain_warning_tree(p_ex_tr9,
                              w(food, severe, 'D_metf', alcohol, r9),
                              Tree)),
    Tree = node(r9, _, [fact(food_interaction(metformin, alcohol, _, _))]).

% Косвенная цепочка длиннее одного ферментного шага добавляет вложенный узел
% с путём влияния: кетоконазол -> CYP3A4 -> флуоксетин -> CYP2C9 -> симвастатин.
:- begin_tests(explain_tree_indirect,
               [setup(( clear_patient(p_ex_tri),
                        add_inhibits(fluoxetine, cyp2c9),
                        add_metabolized_by(fluoxetine, cyp3a4),
                        add_metabolized_by(simvastatin, cyp2c9) )),
                cleanup(( clear_patient(p_ex_tri),
                          remove_inhibits(fluoxetine, cyp2c9),
                          remove_metabolized_by(fluoxetine, cyp3a4),
                          remove_metabolized_by(simvastatin, cyp2c9) ))]).

% Косвенная цепочка длиннее одного ферментного шага добавляет вложенный узел
% с путём влияния. В расширенной БЗ таких цепочек может быть несколько
% (например, через верапамил), поэтому проверяется, что среди потомков есть
% узел indirect_effect с корректным путём от кетоконазола к симвастатину.
% Косвенная цепочка длиннее одного ферментного шага добавляет вложенный узел
% с путём влияния. В базе несколько корректных двухшаговых путей (амиодарон,
% омепразол, флуоксетин), поэтому узел проверяется структурно, а наличие
% пути через флуоксетин — отдельной проверкой результата indirect_effect/3.
test(r2_nested_indirect_node) :-
    clear_patient(p_ex_tri),
    add_prescribed(p_ex_tri, 'D_keto'),
    add_prescribed(p_ex_tri, 'D_simva'),
    once(explain_warning_tree(p_ex_tri,
                              w(interaction, severe, 'D_keto', 'D_simva', r2),
                              Tree)),
    Tree = node(r2, _, Children),
    once(( memberchk(node(indirect_effect,
                          indirect_effect(ketoconazole, simvastatin, Path),
                          PathFacts),
                     Children),
           Path = [ketoconazole, _ | _],
           last(Path, simvastatin),
           length(Path, 5),
           PathFacts \== []
         )),
    findall(P, indirect_effect(ketoconazole, simvastatin, P), Paths),
    once(memberchk([ketoconazole, cyp3a4, fluoxetine, cyp2c9, simvastatin],
                   Paths)).

% --- 5.4 explain_warning_full/3: полное объяснение -------------------------

:- begin_tests(explain_full,
               [setup(clear_patient(p_ex_full)), cleanup(clear_patient(p_ex_full))]).

% RuleId цепочки и корня дерева совпадает с правилом предупреждения.
test(rule_id_consistent) :-
    clear_patient(p_ex_full),
    add_prescribed(p_ex_full, 'D_metf'),
    add_consumes(p_ex_full, alcohol),
    W = w(food, severe, 'D_metf', alcohol, r9),
    once(explain_warning_full(p_ex_full, W, explanation(Chain, Tree, Text))),
    Tree = node(RuleId, _, _),
    RuleId == r9,
    once(append(_, [rule(RuleId, _)], Chain)),
    atom(Text).

% Повторный запрос даёт идентичный результат.
test(repeat_identical) :-
    clear_patient(p_ex_full),
    add_prescribed(p_ex_full, 'D_metf'),
    add_consumes(p_ex_full, alcohol),
    W = w(food, severe, 'D_metf', alcohol, r9),
    once(explain_warning_full(p_ex_full, W, First)),
    once(explain_warning_full(p_ex_full, W, Second)),
    First == Second.

% Невыводимое предупреждение: отказ и неизменность базы знаний.
test(refuses_unknown_warning) :-
    clear_patient(p_ex_full),
    add_prescribed(p_ex_full, 'D_metf'),
    findall(W0, warning(p_ex_full, W0), Before),
    \+ explain_warning(p_ex_full,
                       w(interaction, severe, 'D_keto', 'D_simva', r2),
                       _),
    findall(W0, warning(p_ex_full, W0), After),
    Before == After.
% ---------------------------------------------------------------------------
% 6. Гибридное правило r10 (ML-оценка)
% ---------------------------------------------------------------------------

%% Обёртки над динамическими ml-предикатами определены выше, рядом
%% с остальными обёртками (до первого блока plunit).

:- begin_tests(hybrid_rule,
               [setup(clear_hybrid(p_ml)), cleanup(clear_hybrid(p_ml))]).

test(above_threshold_emits_warning) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.8, moderate),
    warnings_of(p_ml, Warnings),
    findall(W, (member(W, Warnings), W = w(hybrid, _, _, _, _)), Hybrid),
    Hybrid == [w(hybrid, moderate, patient, risk, r10)].

test(below_threshold_no_warning) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.3, moderate),
    warnings_of(p_ml, Warnings),
    \+ member(w(hybrid, _, _, _, r10), Warnings).

test(no_ml_facts_no_warning) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    warnings_of(p_ml, Warnings),
    \+ member(w(hybrid, _, _, _, _), Warnings).

test(coexists_with_r1) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    add_prescribed(p_ml, 'D_asp'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.9, severe),
    warnings_of(p_ml, Warnings),
    member(w(interaction, severe, _, _, r1), Warnings),
    member(w(hybrid, severe, patient, risk, r10), Warnings).

test(escalates_for_elderly) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 70),
    add_prescribed(p_ml, 'D_warf'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.9, moderate),
    warnings_of(p_ml, Warnings),
    member(w(hybrid, severe, patient, risk, r10), Warnings).

test(explanation_chain_and_tree) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.8, moderate),
    W = w(hybrid, moderate, patient, risk, r10),
    once(explain_warning(p_ml, W, Chain)),
    length(Chain, 3),
    Chain = [fact(ml_risk(p_ml, _, moderate)), fact(ml_threshold(_)), rule(r10, _)],
    once(explain_warning_tree(p_ml, W, Tree)),
    Tree = node(r10, hybrid_risk(p_ml), Children),
    length(Children, 2).

test(text_mentions_probability_and_rules) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_warf'),
    add_prescribed(p_ml, 'D_asp'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.8, severe),
    once(explain_warning_text(p_ml, w(hybrid, severe, patient, risk, r10), Text)),
    sub_atom(Text, _, _, _, 'предварительная'),
    sub_atom(Text, _, _, _, 'порог'),
    sub_atom(Text, _, _, _, 'r1').

test(text_without_confirmation) :-
    clear_hybrid(p_ml),
    add_age(p_ml, 40),
    add_prescribed(p_ml, 'D_metf'),
    set_ml_threshold(0.5),
    set_ml_risk(p_ml, 0.8, severe),
    once(explain_warning_text(p_ml, w(hybrid, severe, patient, risk, r10), Text)),
    sub_atom(Text, _, _, _, 'не подтверждена').

:- end_tests(hybrid_rule).

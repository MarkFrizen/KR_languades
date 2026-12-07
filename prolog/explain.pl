%% explain.pl — объяснения предупреждений о лекарственных взаимодействиях
%%
%% НАЗНАЧЕНИЕ
%%   Для предупреждения W, выданного warning/2 (rules.pl), восстанавливает
%%   обоснование: цепочку использованных фактов и правил, дерево доказательства
%%   и человекочитаемый текст на русском языке. Объясняется только то
%%   предупреждение, которое действительно выводится для пациента: запрос для
%%   невыводимого W завершается неуспехом и не изменяет базу знаний.
%%
%% ПОДКЛЮЧЕНИЕ
%%   :- consult('explain.pl').    % из каталога prolog; rules.pl — ниже
%%
%% СХЕМЫ ПУБЛИЧНЫХ ПРЕДИКАТОВ
%%   rule_text(+RuleId, -Text)
%%       Text — краткое описание правила r1..r9.
%%   explain_warning(+PatientId, +W, -Chain)
%%       Chain — список элементов fact(Fact) и rule(RuleId, Text) в порядке
%%       хода вывода; не менее двух элементов; последний элемент — правило,
%%       которым порождено W.
%%   explain_warning_text(+PatientId, +W, -Text)
%%       Обоснование на русском языке: торговые названия участников, причина
%%       и параметры (возраст, фермент, пищевое вещество).
%%   explain_warning_tree(+PatientId, +W, -Tree)
%%       Дерево доказательства (см. ФОРМАТ ДЕРЕВА).
%%   explain_warning_full(+PatientId, +W, -Explanation)
%%       Explanation = explanation(Chain, Tree, Text) — три представления
%%       одного вывода, согласованные по RuleId.
%%
%% ФОРМАТ ЦЕПОЧКИ
%%   Chain = [fact(Fact), ..., rule(RuleId, Text)]
%%   fact(Fact)        — использованный факт базы знаний или пациента:
%%                       interaction/5, inhibits/2, metabolized_by/2, acts_on/2,
%%                       contraindicated/3, min_age/2, patient_age/2, causes/2,
%%                       food_interaction/4, drug/5, а также
%%                       indirect_effect/3 (косвенная цепочка влияния).
%%   rule(RuleId,Text) — применённое правило и его описание (rule_text/2).
%%   Порядок элементов — как при выводе: сначала факты, затем правило.
%%
%% ФОРМАТ ДЕРЕВА
%%   Tree = node(RuleId, Goal, Children) | fact(Fact)
%%   node(RuleId, Goal, Children) — узел правила: Goal описывает доказываемое
%%       утверждение, Children — поддеревья (факты и вложенные узлы).
%%   fact(Fact) — лист дерева: факт, на котором держится вывод.
%%   Для r2 Children = [fact(inhibits(...)), fact(metabolized_by(...))];
%%   если между участниками есть косвенная цепочка длиннее одного ферментного
%%   шага, добавляется узел
%%       node(indirect_effect, indirect_effect(Inh, Sub, Path), PathFacts),
%%   где Path — путь влияния, PathFacts — факты шагов цепочки.
%%
%% ПРИМЕРЫ (swipl из каталога prolog; проверены как написано)
%%
%%   ?- assertz(prescribed(p_demo, 'D_keto')),
%%      assertz(prescribed(p_demo, 'D_simva')),
%%      explain_warning(p_demo, w(interaction, severe, 'D_keto', 'D_simva', r2), Chain).
%%   Chain = [fact(inhibits(ketoconazole, cyp3a4)), fact(metabolized_by(simvastatin, cyp3a4)), rule(r2, 'Фармакокинетическое взаимодействие: ингибирование фермента метаболизма')].
%%
%%   ?- explain_warning_tree(p_demo, w(interaction, severe, 'D_keto', 'D_simva', r2), Tree).
%%   Tree = node(r2, interaction('D_keto', 'D_simva'), [fact(inhibits(ketoconazole, cyp3a4)), fact(metabolized_by(simvastatin, cyp3a4))]).
%%
%%   ?- explain_warning_text(p_demo, w(interaction, severe, 'D_keto', 'D_simva', r2), Text).
%%   Text = 'Фармакокинетическое взаимодействие: ингибирование фермента метаболизма. препараты Кетоконазол и Симвастатин: ингибирование фермента CYP3A4 повышает концентрацию метаболизируемого препарата'.
%%
%%   Очистка демонстрационных фактов:
%%   ?- retractall(prescribed(p_demo, _)).

:- consult('rules.pl').

:- use_module(library(lists)).

% ---------------------------------------------------------------------------
% ТЕКСТЫ ПРАВИЛ
% ---------------------------------------------------------------------------

%% rule_text(+RuleId, -Text)
%  Краткое описание правила; используется в цепочке и тексте объяснения.
rule_text(r1, 'Явное взаимодействие двух назначенных препаратов').
rule_text(r2, 'Фармакокинетическое взаимодействие: ингибирование фермента метаболизма').
rule_text(r3, 'Фармакодинамическое взаимодействие: общая точка приложения').
rule_text(r4, 'Противопоказание при заболевании пациента').
rule_text(r5, 'Возрастное ограничение препарата').
rule_text(r6, 'Правило, не порождающее отдельного предупреждения').
rule_text(r7, 'Дублирование действующего вещества').
rule_text(r8, 'Суммация побочного эффекта').
rule_text(r9, 'Пищевое взаимодействие').
rule_text(r10, 'Гибридная оценка риска: ML-модель и подтверждение правилами').

% ---------------------------------------------------------------------------
% ЦЕПОЧКА ВЫВОДА
% ---------------------------------------------------------------------------

%% explain_warning(+PatientId, +W, -Chain)
%  Сначала проверяется выводимость W (warning/2); при неуспехе — отказ без
%  каких-либо изменений базы знаний. Затем восстанавливаются факты,
%  использованные правилом W, и само правило.
explain_warning(PatientId, W, Chain) :-
    once(warning(PatientId, W)),
    W = w(_, _, A, B, RuleId),
    once(rule_facts(RuleId, PatientId, A, B, Facts0)),
    (   RuleId == r2,
        r2_direction(Facts0, Inhibitor, Substrate),
        once(long_indirect_path(Inhibitor, Substrate, Path))
    ->  append(Facts0,
               [fact(indirect_effect(Inhibitor, Substrate, Path))],
               Facts)
    ;   Facts = Facts0
    ),
    once(rule_text(RuleId, Text)),
    append(Facts, [rule(RuleId, Text)], Chain).

%% warning_facts(+RuleId, +PatientId, +A, +B, -Facts)
%  Факты, на которые опирается правило RuleId для участников A и B.
rule_facts(r1, _, DrugA, DrugB,
           [fact(interaction(IngA, IngB, Type, Severity, Mechanism))]) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    once(( interaction(IngA, IngB, Type, Severity, Mechanism)
         ; interaction(IngB, IngA, Type, Severity, Mechanism)
         )).

rule_facts(r2, _, DrugA, DrugB, Facts) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    (   inhibits(IngA, Enzyme),
        metabolized_by(IngB, Enzyme)
    ->  Facts = [fact(inhibits(IngA, Enzyme)),
                 fact(metabolized_by(IngB, Enzyme))]
    ;   inhibits(IngB, Enzyme),
        metabolized_by(IngA, Enzyme),
        Facts = [fact(inhibits(IngB, Enzyme)),
                 fact(metabolized_by(IngA, Enzyme))]
    ).

rule_facts(r3, _, DrugA, DrugB,
           [fact(acts_on(IngA, Target)), fact(acts_on(IngB, Target))]) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    once(acts_on(IngA, Target)),
    once(acts_on(IngB, Target)),
    IngA \== IngB.

rule_facts(r4, _, Drug, Code, [fact(contraindicated(Ingredient, Code, Kind))]) :-
    drug(Drug, _, Ingredient, _, _),
    once(contraindicated(Ingredient, Code, Kind)).

rule_facts(r5, PatientId, Drug, MinAge,
           [fact(min_age(Ingredient, MinAge)), fact(patient_age(PatientId, Age))]) :-
    drug(Drug, _, Ingredient, _, _),
    once(patient_age(PatientId, Age)).

rule_facts(r7, _, DrugA, DrugB,
           [fact(drug(DrugA, TradeA, Ingredient, FormA, DoseA)),
            fact(drug(DrugB, TradeB, Ingredient, FormB, DoseB))]) :-
    drug(DrugA, TradeA, Ingredient, FormA, DoseA),
    drug(DrugB, TradeB, Ingredient, FormB, DoseB),
    DrugA \== DrugB.

rule_facts(r8, _, DrugA, DrugB,
           [fact(causes(IngA, Effect)), fact(causes(IngB, Effect))]) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    once(( causes(IngA, Effect),
           causes(IngB, Effect),
           side_effect(Effect, _, _, _)
         )).

rule_facts(r9, _, Drug, Substance,
           [fact(food_interaction(Ingredient, Substance, Severity, Mechanism))]) :-
    drug(Drug, _, Ingredient, _, _),
    once(food_interaction(Ingredient, Substance, Severity, Mechanism)).

rule_facts(r10, PatientId, patient, risk,
           [fact(ml_risk(PatientId, Probability, Severity)),
            fact(ml_threshold(Threshold))]) :-
    once(ml_risk(PatientId, Probability, Severity)),
    once(ml_threshold(Threshold)).

%% r2_direction(+Facts, -Inhibitor, -Substrate)
%  Направление пары r2: кто ингибирует фермент, а кто им метаболизируется.
r2_direction([fact(inhibits(Inhibitor, _)), fact(metabolized_by(Substrate, _))],
             Inhibitor, Substrate).

%% long_indirect_path(+A, +B, -Path)
%  Косвенная цепочка длиннее одного ферментного шага (более трёх элементов);
%  нужна для вложенного узла дерева и дополнительного элемента цепочки.
long_indirect_path(A, B, Path) :-
    findall(Candidate, indirect_effect(A, B, Candidate), Candidates),
    member(Path, Candidates),
    length(Path, Length),
    Length > 3,
    !.

% ---------------------------------------------------------------------------
% ДЕРЕВО ДОКАЗАТЕЛЬСТВА
% ---------------------------------------------------------------------------

%% explain_warning_tree(+PatientId, +W, -Tree)
explain_warning_tree(PatientId, W, Tree) :-
    once(warning(PatientId, W)),
    W = w(_, _, A, B, RuleId),
    once(tree_node(RuleId, PatientId, A, B, Tree)).

%% tree_node(+RuleId, +PatientId, +A, +B, -Tree)
%  Корень помечен правилом W; листья — использованные факты.
tree_node(r1, _, DrugA, DrugB,
          node(r1, interaction(DrugA, DrugB), Facts)) :-
    rule_facts(r1, _, DrugA, DrugB, Facts).

tree_node(r2, _, DrugA, DrugB,
          node(r2, interaction(DrugA, DrugB), Children)) :-
    rule_facts(r2, _, DrugA, DrugB, Facts),
    (   r2_direction(Facts, Inhibitor, Substrate),
        once(long_indirect_path(Inhibitor, Substrate, Path))
    ->  path_leaf_facts(Path, PathFacts),
        append(Facts,
               [node(indirect_effect,
                     indirect_effect(Inhibitor, Substrate, Path),
                     PathFacts)],
               Children)
    ;   Children = Facts
    ).

tree_node(r3, _, DrugA, DrugB,
          node(r3, interaction(DrugA, DrugB), Facts)) :-
    rule_facts(r3, _, DrugA, DrugB, Facts).

tree_node(r4, _, Drug, Code,
          node(r4, contraindication(Drug, Code), Facts)) :-
    rule_facts(r4, _, Drug, Code, Facts).

tree_node(r5, _, Drug, MinAge,
          node(r5, age_restriction(Drug, MinAge), Facts)) :-
    rule_facts(r5, _, Drug, MinAge, Facts).

tree_node(r7, _, DrugA, DrugB,
          node(r7, duplication(DrugA, DrugB), Facts)) :-
    rule_facts(r7, _, DrugA, DrugB, Facts).

tree_node(r8, _, DrugA, DrugB,
          node(r8, side_effect_sum(DrugA, DrugB), Facts)) :-
    rule_facts(r8, _, DrugA, DrugB, Facts).

tree_node(r9, _, Drug, Substance,
          node(r9, food(Drug, Substance), Facts)) :-
    rule_facts(r9, _, Drug, Substance, Facts).

tree_node(r10, PatientId, patient, risk,
          node(r10, hybrid_risk(PatientId), Facts)) :-
    rule_facts(r10, PatientId, patient, risk, Facts).

%% path_leaf_facts(+Path, -Facts)
%  Факты шагов цепочки: для каждой тройки [A, E, B] —
%  inhibits(A, E) и metabolized_by(B, E).
path_leaf_facts([DrugA, Enzyme, DrugB|Rest],
                [fact(inhibits(DrugA, Enzyme)),
                 fact(metabolized_by(DrugB, Enzyme))|Facts]) :-
    (   Rest == []
    ->  Facts = []
    ;   path_leaf_facts([DrugB|Rest], Facts)
    ).

% ---------------------------------------------------------------------------
% ТЕКСТОВОЕ ОБЪЯСНЕНИЕ
% ---------------------------------------------------------------------------

%% explain_warning_text(+PatientId, +W, -Text)
explain_warning_text(PatientId, W, Text) :-
    once(warning(PatientId, W)),
    W = w(_, _, A, B, RuleId),
    once(rule_text(RuleId, RuleText)),
    once(warning_detail(PatientId, RuleId, A, B, Detail)),
    format(atom(Text), '~w. ~w', [RuleText, Detail]).

%% warning_detail(+PatientId, +RuleId, +A, +B, -Detail)
%  Причина и параметры предупреждения на русском языке.
warning_detail(_, r1, DrugA, DrugB, Detail) :-
    drug(DrugA, TradeA, IngA, _, _),
    drug(DrugB, TradeB, IngB, _, _),
    (   interaction(IngA, IngB, _, _, Mechanism)
    ->  true
    ;   interaction(IngB, IngA, _, _, Mechanism)
    ),
    format(atom(Detail), 'препараты ~w и ~w: ~w',
           [TradeA, TradeB, Mechanism]).

warning_detail(_, r2, DrugA, DrugB, Detail) :-
    drug(DrugA, TradeA, IngA, _, _),
    drug(DrugB, TradeB, IngB, _, _),
    (   inhibits(IngA, Enzyme),
        metabolized_by(IngB, Enzyme)
    ->  true
    ;   inhibits(IngB, Enzyme),
        metabolized_by(IngA, Enzyme)
    ),
    enzyme(Enzyme, EnzymeName, _),
    format(atom(Detail),
           'препараты ~w и ~w: ингибирование фермента ~w повышает концентрацию метаболизируемого препарата',
           [TradeA, TradeB, EnzymeName]).

warning_detail(_, r3, DrugA, DrugB, Detail) :-
    drug(DrugA, TradeA, IngA, _, _),
    drug(DrugB, TradeB, IngB, _, _),
    acts_on(IngA, Target),
    acts_on(IngB, Target),
    enzyme(Target, TargetName, _),
    format(atom(Detail), 'препараты ~w и ~w действуют на общую мишень ~w',
           [TradeA, TradeB, TargetName]).

warning_detail(_, r4, Drug, Code, Detail) :-
    drug(Drug, TradeName, Ingredient, _, _),
    once(contraindicated(Ingredient, Code, Kind)),
    once(disease(Code, DiseaseName)),
    kind_text(Kind, KindText),
    format(atom(Detail),
           'препарат ~w противопоказан (~w) при заболевании «~w» (~w)',
           [TradeName, KindText, DiseaseName, Code]).

warning_detail(PatientId, r5, Drug, MinAge, Detail) :-
    drug(Drug, TradeName, _, _, _),
    once(patient_age(PatientId, Age)),
    format(atom(Detail),
           'препарат ~w не рекомендуется детям до ~w лет; возраст пациента — ~w лет',
           [TradeName, MinAge, Age]).

warning_detail(_, r7, DrugA, DrugB, Detail) :-
    drug(DrugA, TradeA, Ingredient, _, _),
    drug(DrugB, TradeB, _, _, _),
    active_ingredient(Ingredient, IngredientName, _, _),
    format(atom(Detail),
           'препараты ~w и ~w содержат одно действующее вещество — ~w',
           [TradeA, TradeB, IngredientName]).

warning_detail(_, r8, DrugA, DrugB, Detail) :-
    drug(DrugA, TradeA, IngA, _, _),
    drug(DrugB, TradeB, IngB, _, _),
    causes(IngA, Effect),
    causes(IngB, Effect),
    side_effect(Effect, Description, _, _),
    format(atom(Detail), 'препараты ~w и ~w усиливают общий побочный эффект: ~w',
           [TradeA, TradeB, Description]).

warning_detail(_, r9, Drug, Substance, Detail) :-
    drug(Drug, TradeName, Ingredient, _, _),
    once(food_interaction(Ingredient, Substance, _, Mechanism)),
    substance_text(Substance, SubstanceName),
    format(atom(Detail), 'вещество ~w несовместимо с препаратом ~w: ~w',
           [SubstanceName, TradeName, Mechanism]).

warning_detail(PatientId, r10, patient, risk, Detail) :-
    once(ml_risk(PatientId, Probability, BaseSeverity)),
    once(ml_threshold(Threshold)),
    effective_severity(BaseSeverity, PatientId, Severity),
    severity_text(Severity, SeverityText),
    (   findall(Rule,
                ( symbolic_warning(PatientId, w(_, _, _, _, Rule)),
                  Rule \== r10
                ),
                RuleList0),
        sort(RuleList0, RuleList),
        RuleList \== []
    ->  atomic_list_concat(RuleList, ', ', RulesText),
        format(atom(Detail),
               'модель оценила риск как «~w» (p=~2f, порог ~2f); правила подтверждают: ~w. Оценка предварительная и не заменяет правила',
               [SeverityText, Probability, Threshold, RulesText])
    ;   format(atom(Detail),
               'модель оценила риск как «~w» (p=~2f, порог ~2f); символьными правилами оценка не подтверждена. Оценка предварительная и не заменяет правила',
               [SeverityText, Probability, Threshold])
    ).

%% severity_text(+Severity, -Text)
severity_text(none, 'нет риска').
severity_text(minor, 'незначительный').
severity_text(moderate, 'умеренный').
severity_text(severe, 'тяжёлый').

%% kind_text(+Kind, -Text)
kind_text(absolute, 'абсолютное').
kind_text(relative, 'относительное').

%% substance_text(+Substance, -Text)
substance_text(alcohol, 'алкоголь').
substance_text(grapefruit, 'грейпфрут').
substance_text(Substance, Text) :-
    Substance \== alcohol,
    Substance \== grapefruit,
    format(atom(Text), '~w', [Substance]).

% ---------------------------------------------------------------------------
% ПОЛНОЕ ОБЪЯСНЕНИЕ
% ---------------------------------------------------------------------------

%% explain_warning_full(+PatientId, +W, -Explanation)
%  Explanation = explanation(Chain, Tree, Text): все три представления
%  согласованы, так как каждое строится для одного и того же W.
explain_warning_full(PatientId, W, explanation(Chain, Tree, Text)) :-
    explain_warning(PatientId, W, Chain),
    explain_warning_tree(PatientId, W, Tree),
    explain_warning_text(PatientId, W, Text).
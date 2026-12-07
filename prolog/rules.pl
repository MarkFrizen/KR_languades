%% rules.pl — правила вывода предупреждений о лекарственных взаимодействиях
%%
%% НАЗНАЧЕНИЕ
%%   Выводит из фактов knowledge.pl предупреждения для конкретного пациента:
%%   явные и производные взаимодействия назначенных препаратов, противопоказания
%%   при заболеваниях, возрастные ограничения, дублирование действующего
%%   вещества, суммацию побочных эффектов и пищевые взаимодействия.
%%   Основной режим — обратный вывод: warning/2 вычисляется сверху вниз от цели.
%%   Прямой вывод (materialize/0 -> cached_interaction/4, cached_indirect/3,
%%   indirect_effect/3) добавляется в разделе 4; здесь объявлены только
%%   динамические кэши.
%%
%% ПОДКЛЮЧЕНИЕ
%%   :- consult('rules.pl').    % из каталога prolog; knowledge.pl подключается ниже
%%
%% СХЕМЫ ПУБЛИЧНЫХ ПРЕДИКАТОВ
%%   warning(+PatientId, -W)
%%       W = w(Type, Severity, A, B, RuleId). Единственная точка выдачи:
%%       результат нормализован, дедуплицирован и отсортирован.
%%       Type     ∈ {interaction, contraindication, age, duplication, side_effect, food}
%%       Severity ∈ {minor, moderate, severe}
%%       A        — идентификатор препарата ('D_warf'); для одиночных
%%                  предупреждений r4/r5/r9 — единственный участник пары;
%%       B        — второй препарат пары (r1, r2, r3, r7, r8) либо
%%                  диагностический параметр: код МКБ (r4), минимальный
%%                  возраст (r5), пищевое вещество (r9).
%%       Пары препаратов — в каноническом порядке A @< B.
%%   severity_rank(?Severity, ?Rank)
%%       minor = 1, moderate = 2, severe = 3.
%%   effective_severity(+Base, +PatientId, -Effective)
%%       Эскалация moderate -> severe при patient_age(PatientId, Age), Age >= 65;
%%       иначе Effective = Base.
%%   derived_interaction(?DrugA, ?DrugB, ?Type, ?Severity)
%%       Производные взаимодействия уровня препаратов, каноническая пара
%%       A @< B: pharmacokinetic/severe (r2), pharmacodynamic/moderate (r3).
%%       От пациента не зависит; в warning/2 серьёзность проходит через
%%       effective_severity/3.
%%   cached_interaction(?DrugA, ?DrugB, ?Severity, ?Mechanism)
%%       Динамический кэш прямого вывода уровня препаратов; заполняется
%%       materialize/0 (раздел 4). DrugA, DrugB — идентификаторы препаратов
%%       ('D_warf'); Severity ∈ {minor, moderate, severe}; Mechanism — текст.
%%   cached_indirect(?IngA, ?IngB, ?Path)
%%       Динамический кэш косвенных цепочек уровня веществ; заполняется
%%       materialize/0 (раздел 4). IngA, IngB — атомы действующих веществ
%%       (ketoconazole); Path — цепочка «вещество, фермент, вещество, ...».
%%   materialize/0                        (раздел 4) насыщение обоих кэшей
%%   indirect_effect(+A, +B, -Path)       (раздел 4) рекурсивная цепочка
%%                                        «ингибирование -> метаболизм»
%%   rule_mechanism(+RuleId, +DrugA, +DrugB, -Text)
%%       Текст механизма для правил пар (r1, r2, r3, r7, r8); используется
%%       тестами и модулем объяснений (раздел 5).
%%
%% ДИНАМИЧЕСКИЕ ПРЕДИКАТЫ ПАЦИЕНТА
%%   Факты задаются через assertz/1 и убираются retractall/1; в rules.pl
%%   демонстрационных фактов нет.
%%   patient_age(+PatientId, +Age)          возраст в годах
%%   patient_disease(+PatientId, +IcdCode)  заболевание пациента (МКБ-10)
%%   prescribed(+PatientId, +DrugId)        назначенный препарат
%%   consumes(+PatientId, +Substance)       употребляемое вещество (alcohol | grapefruit)
%%
%% ПРАВИЛА
%%   r1  явное interaction/5 для двух назначенных препаратов (проверяются оба порядка)
%%   r2  ингибирование фермента: inhibits(I1,E), metabolized_by(I2,E), I1 \== I2
%%   r3  общая точка приложения: acts_on(I1,T), acts_on(I2,T), I1 \== I2
%%   r4  противопоказание: contraindicated(I,Code,absolute|relative)
%%   r5  возраст меньше min_age(I,Min); ровно на границе предупреждения нет
%%   r6  отдельного предупреждения не создаёт (в исходных документах не раскрыто)
%%   r7  дублирование вещества: два разных drug/5 с одним IngredientId
%%   r8  суммация побочного эффекта: causes(I1,SE), causes(I2,SE), I1 \== I2
%%   r9  пищевое взаимодействие: food_interaction(I,Sub) + consumes(P,Sub)
%%
%% ЗАФИКСИРОВАННЫЕ ДОПУЩЕНИЯ
%%   - r5 всегда severe (спецификация не задаёт серьёзность явно);
%%   - r7 всегда moderate (спецификация не задаёт серьёзность явно);
%%   - r8 имеет тип side_effect, серьёзность берётся из side_effect/4;
%%   - r4: absolute -> severe, relative -> moderate; не эскалируется;
%%   - r5 и r9 не эскалируются: серьёзность задана правилом/фактом;
%%   - эскалация moderate -> severe (возраст >= 65) применяется к r1, r2, r3, r8.
%%
%% ДЕДУПЛИКАЦИЯ И ПОРЯДОК
%%   Ключ дедупликации — (Type, A, B) в каноническом порядке. Из группы
%%   выбирается предупреждение с максимальной серьёзностью, при равенстве —
%%   с меньшим RuleId. Сортировка выдачи: severe -> moderate -> minor, внутри
%%   одинаковой серьёзности — по RuleId, затем по A и B.

:- consult('knowledge.pl').

:- use_module(library(lists)).

:- dynamic patient_age/2.
:- dynamic patient_disease/2.
:- dynamic prescribed/2.
:- dynamic consumes/2.
:- dynamic cached_interaction/4.
:- dynamic cached_indirect/3.
:- dynamic ml_risk/3.
:- dynamic ml_threshold/1.

% ---------------------------------------------------------------------------
% СЕРЬЁЗНОСТЬ
% ---------------------------------------------------------------------------

%% severity_rank(?Severity, ?Rank)
severity_rank(minor, 1).
severity_rank(moderate, 2).
severity_rank(severe, 3).

%% effective_severity(+Base, +PatientId, -Effective)
%  Эскалация серьёзности для пожилых пациентов: moderate -> severe при 65+.
effective_severity(Base, PatientId, Effective) :-
    (   Base == moderate,
        patient_age(PatientId, Age),
        integer(Age),
        Age >= 65
    ->  Effective = severe
    ;   Effective = Base
    ).

% ---------------------------------------------------------------------------
% ПРОИЗВОДНЫЕ ВЗАИМОДЕЙСТВИЯ (каноническая пара A @< B)
% ---------------------------------------------------------------------------

%% derived_interaction(?DrugA, ?DrugB, ?Type, ?Severity)
derived_interaction(DrugA, DrugB, pharmacokinetic, severe) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    DrugA @< DrugB,
    IngA \== IngB,
    (   inhibits(IngA, Enzyme), metabolized_by(IngB, Enzyme)
    ;   inhibits(IngB, Enzyme), metabolized_by(IngA, Enzyme)
    ).

derived_interaction(DrugA, DrugB, pharmacodynamic, moderate) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    DrugA @< DrugB,
    IngA \== IngB,
    acts_on(IngA, Target),
    acts_on(IngB, Target).

% ---------------------------------------------------------------------------
% ПРАВИЛА-КАНДИДАТЫ (до нормализации, дедупликации и сортировки)
% ---------------------------------------------------------------------------

%% contraindication_severity(+Kind, -Severity)
contraindication_severity(absolute, severe).
contraindication_severity(relative, moderate).

%% warning_raw(+PatientId, -W)
%  r1: явное взаимодействие веществ двух назначенных препаратов.
warning_raw(PatientId, w(interaction, Effective, DrugA, DrugB, r1)) :-
    prescribed(PatientId, DrugA),
    prescribed(PatientId, DrugB),
    DrugA \== DrugB,
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    (   interaction(IngA, IngB, _, Base, _)
    ;   interaction(IngB, IngA, _, Base, _)
    ),
    effective_severity(Base, PatientId, Effective).

%  r2: ингибирование фермента, метаболизирующего другой препарат.
warning_raw(PatientId, w(interaction, Effective, DrugA, DrugB, r2)) :-
    prescribed(PatientId, DrugA),
    prescribed(PatientId, DrugB),
    DrugA \== DrugB,
    derived_interaction(DrugA, DrugB, pharmacokinetic, Base),
    effective_severity(Base, PatientId, Effective).

%  r3: общая точка приложения (фармакодинамика).
warning_raw(PatientId, w(interaction, Effective, DrugA, DrugB, r3)) :-
    prescribed(PatientId, DrugA),
    prescribed(PatientId, DrugB),
    DrugA \== DrugB,
    derived_interaction(DrugA, DrugB, pharmacodynamic, Base),
    effective_severity(Base, PatientId, Effective).

%  r4: противопоказание при заболевании пациента; не эскалируется.
warning_raw(PatientId, w(contraindication, Severity, Drug, Code, r4)) :-
    prescribed(PatientId, Drug),
    drug(Drug, _, Ingredient, _, _),
    patient_disease(PatientId, Code),
    contraindicated(Ingredient, Code, Kind),
    contraindication_severity(Kind, Severity).

%  r5: возраст пациента ниже минимального возраста препарата.
warning_raw(PatientId, w(age, severe, Drug, MinAge, r5)) :-
    prescribed(PatientId, Drug),
    drug(Drug, _, Ingredient, _, _),
    min_age(Ingredient, MinAge),
    patient_age(PatientId, Age),
    integer(Age),
    Age < MinAge.

%  r7: два разных препарата с одним действующим веществом.
warning_raw(PatientId, w(duplication, moderate, DrugA, DrugB, r7)) :-
    prescribed(PatientId, DrugA),
    prescribed(PatientId, DrugB),
    DrugA @< DrugB,
    drug(DrugA, _, Ingredient, _, _),
    drug(DrugB, _, Ingredient, _, _).

%  r8: суммация одинакового побочного эффекта двух препаратов.
warning_raw(PatientId, w(side_effect, Effective, DrugA, DrugB, r8)) :-
    prescribed(PatientId, DrugA),
    prescribed(PatientId, DrugB),
    DrugA \== DrugB,
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    IngA \== IngB,
    causes(IngA, Effect),
    causes(IngB, Effect),
    side_effect(Effect, _, _, Base),
    effective_severity(Base, PatientId, Effective).

%  r9: употребляемое вещество взаимодействует с назначенным препаратом.
warning_raw(PatientId, w(food, Severity, Drug, Substance, r9)) :-
    prescribed(PatientId, Drug),
    drug(Drug, _, Ingredient, _, _),
    consumes(PatientId, Substance),
    food_interaction(Ingredient, Substance, Severity, _).

%  r10: гибридное предупреждение по предварительной ML-оценке риска.
%  Модель даёт вероятность и класс, ядро решает, превышен ли порог, и
%  применяет ту же эскалацию серьёзности для пожилых пациентов.
warning_raw(PatientId, w(hybrid, Effective, patient, risk, r10)) :-
    ml_risk(PatientId, Probability, Base),
    ml_threshold(Threshold),
    Probability > Threshold,
    effective_severity(Base, PatientId, Effective).

% ---------------------------------------------------------------------------
% СИМВОЛЬНЫЕ ПРЕДУПРЕЖДЕНИЯ (без гибридного r10)
% ---------------------------------------------------------------------------

%% symbolic_warning(+PatientId, -W)
%  Те же кандидаты, что и warning_raw/2, но без r10; используется для
%  подтверждения ML-оценки в объяснении и не вызывает warning/2 (нет рекурсии).
symbolic_warning(PatientId, W) :-
    warning_raw(PatientId, W),
    W = w(_, _, _, _, Rule),
    Rule \== r10.

% ---------------------------------------------------------------------------
% ПУБЛИЧНАЯ ВЫДАЧА: НОРМАЛИЗАЦИЯ, ДЕДУПЛИКАЦИЯ, СОРТИРОВКА
% ---------------------------------------------------------------------------

%% warning(+PatientId, -W)
%  Единственная точка выдачи предупреждений: перечисляет их по одному
%  в порядке severe -> moderate -> minor (findall/Warning даёт полный список).
warning(PatientId, W) :-
    findall(Raw, warning_raw(PatientId, Raw), RawList),
    normalize_warnings(RawList, Normalized),
    dedupe_warnings(Normalized, Deduped),
    sort_warnings(Deduped, Sorted),
    member(W, Sorted).

%% pair_rule(?RuleId)
%  Правила, у которых оба участника — препараты и пара канонизируется.
pair_rule(r1).
pair_rule(r2).
pair_rule(r3).
pair_rule(r7).
pair_rule(r8).

%% normalize_warnings(+Warnings, -Normalized)
normalize_warnings([], []).
normalize_warnings([Warning|Rest], [Normalized|NormalizedRest]) :-
    normalize_warning(Warning, Normalized),
    normalize_warnings(Rest, NormalizedRest).

%% normalize_warning(+Warning, -Normalized)
normalize_warning(w(Type, Severity, A, B, Rule), Normalized) :-
    (   pair_rule(Rule),
        B @< A
    ->  Normalized = w(Type, Severity, B, A, Rule)
    ;   Normalized = w(Type, Severity, A, B, Rule)
    ).

%% dedupe_warnings(+Warnings, -Deduped)
%  Одно предупреждение на ключ (Type, A, B): максимальная серьёзность,
%  при равенстве — меньший RuleId.
dedupe_warnings(Warnings, Deduped) :-
    findall(Key-W,
            ( member(W, Warnings),
              warning_pair_key(W, Key)
            ),
            Keyed),
    keysort(Keyed, Sorted),
    collapse_keyed(Sorted, Deduped).

%% warning_pair_key(+Warning, -Key)
warning_pair_key(w(Type, _, A, B, _), Type-A-B).

%% collapse_keyed(+Keyed, -Deduped)
collapse_keyed([], []).
collapse_keyed([Key-Warning|Rest], [Best|BestRest]) :-
    take_same_key(Rest, Key, SameTail, Remaining),
    best_warning([Warning|SameTail], Best),
    collapse_keyed(Remaining, BestRest).

%% take_same_key(+Keyed, +Key, -SameGroup, -Rest)
take_same_key([Key-Warning|Rest], Key, [Warning|Same], Remaining) :-
    !,
    take_same_key(Rest, Key, Same, Remaining).
take_same_key(Rest, _, [], Rest).

%% best_warning(+Warnings, -Best)
best_warning(Warnings, Best) :-
    predsort(compare_preference, Warnings, [Best|_]).

%% compare_preference(-Order, +W1, +W2)
compare_preference(Order, W1, W2) :-
    preference_key(W1, Key1),
    preference_key(W2, Key2),
    compare(Order, Key1, Key2).

%% preference_key(+Warning, -Key)
%  Меньше — лучше: выше серьёзность, затем меньший RuleId.
preference_key(w(_, Severity, _, _, Rule), pref(NegRank, Rule)) :-
    severity_rank(Severity, Rank),
    NegRank is -Rank.

%% sort_warnings(+Warnings, -Sorted)
sort_warnings(Warnings, Sorted) :-
    predsort(compare_warning, Warnings, Sorted).

%% compare_warning(-Order, +W1, +W2)
compare_warning(Order, W1, W2) :-
    warning_sort_key(W1, Key1),
    warning_sort_key(W2, Key2),
    compare(Order, Key1, Key2).

%% warning_sort_key(+Warning, -Key)
%  severe -> moderate -> minor, затем RuleId, затем A и B.
warning_sort_key(w(_, Severity, A, B, Rule), key(NegRank, Rule, A, B)) :-
    severity_rank(Severity, Rank),
    NegRank is -Rank.

% ---------------------------------------------------------------------------
% МЕХАНИЗМЫ (текстовое описание для тестов и модуля объяснений)
% ---------------------------------------------------------------------------

%% rule_mechanism(+RuleId, +DrugA, +DrugB, -Text)
rule_mechanism(r1, DrugA, DrugB, Text) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    (   interaction(IngA, IngB, _, _, Mechanism)
    ;   interaction(IngB, IngA, _, _, Mechanism)
    ),
    Text = Mechanism.

rule_mechanism(r2, DrugA, DrugB, Text) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    (   inhibits(IngA, Enzyme), metabolized_by(IngB, Enzyme)
    ;   inhibits(IngB, Enzyme), metabolized_by(IngA, Enzyme)
    ),
    enzyme(Enzyme, EnzymeName, _),
    format(atom(Text),
           'Ингибирование фермента ~w: концентрация метаболизируемого препарата возрастает',
           [EnzymeName]).

rule_mechanism(r3, DrugA, DrugB, Text) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    IngA \== IngB,
    acts_on(IngA, Target),
    acts_on(IngB, Target),
    enzyme(Target, TargetName, _),
    format(atom(Text),
           'Оба препарата действуют на общую мишень ~w',
           [TargetName]).

rule_mechanism(r7, DrugA, DrugB, Text) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    IngA == IngB,
    active_ingredient(IngA, IngredientName, _, _),
    format(atom(Text),
           'Дублирование действующего вещества ~w',
           [IngredientName]).

rule_mechanism(r8, DrugA, DrugB, Text) :-
    drug(DrugA, _, IngA, _, _),
    drug(DrugB, _, IngB, _, _),
    IngA \== IngB,
    causes(IngA, Effect),
    causes(IngB, Effect),
    side_effect(Effect, Description, _, _),
    format(atom(Text),
           'Суммация побочного эффекта: ~w',
           [Description]).

% ---------------------------------------------------------------------------
% ПРЯМОЙ ВЫВОД И РЕКУРСИЯ (раздел 4)
% ---------------------------------------------------------------------------

%% max_indirect_depth(-MaxDepth)
%  Предохранитель рекурсии indirect_effect/3: не более 3 переходов
%  «препарат -> фермент -> препарат» в одной цепочке. Глубина 3 сохраняет
%  осмысленные двух- и трёхшаговые цепочки и отсекает шум, который давали
%  длинные обходы графа (см. change add-benchmark-and-scenarios).
max_indirect_depth(3).

%% materialize/0
%  Насыщает оба динамических кэша результатами прямого вывода.
%  Сначала кэши очищаются (идемпотентность), затем в них заносятся:
%    - cached_interaction/4 — только производные взаимодействия препаратов
%      derived_interaction/4; DrugA, DrugB — id препаратов, Severity из домена
%      {minor, moderate, severe}; механизм берётся из rule_mechanism/4
%      (r2 — с именем фермента, r3 — с именем мишени);
%    - cached_indirect/3 — все косвенные цепочки indirect_effect/3
%      (design.md, решение 9). Уровень веществ: IngA, IngB — атомы веществ,
%      Path — цепочка «вещество, фермент, вещество, ...».
%  Вещества в id препаратов здесь не отображаются: materialize/0 не зависит
%  от пациента, а серьёзность косвенного влияния правилами не задана,
%  поэтому косвенные результаты не попадают в cached_interaction/4.
materialize :-
    retractall(cached_interaction(_, _, _, _)),
    retractall(cached_indirect(_, _, _)),
    forall(derived_interaction(DrugA, DrugB, Type, Severity),
           cache_derived(DrugA, DrugB, Type, Severity)),
    forall(indirect_effect(IngA, IngB, Path),
           assertz(cached_indirect(IngA, IngB, Path))).

%% cache_derived(+DrugA, +DrugB, +Type, +Severity)
%  Заносит производное взаимодействие в кэш с текстом механизма.
cache_derived(DrugA, DrugB, pharmacokinetic, Severity) :-
    once(rule_mechanism(r2, DrugA, DrugB, Text)),
    assertz(cached_interaction(DrugA, DrugB, Severity, Text)).
cache_derived(DrugA, DrugB, pharmacodynamic, Severity) :-
    once(rule_mechanism(r3, DrugA, DrugB, Text)),
    assertz(cached_interaction(DrugA, DrugB, Severity, Text)).

%% path_mechanism(+Path, -Text)
%  Текст механизма для косвенной цепочки: названия препаратов и ферментов.
%  Кэш cached_indirect/3 хранит структурный Path; текст строится по требованию.
path_mechanism(Path, Text) :-
    path_node_texts(Path, Texts),
    atomic_list_concat(Texts, ' -> ', Joined),
    format(atom(Text), 'Косвенное влияние по цепочке: ~w', [Joined]).

%% path_node_texts(+Path, -Texts)
path_node_texts([], []).
path_node_texts([Node|Rest], [Text|Texts]) :-
    path_node_text(Node, Text),
    path_node_texts(Rest, Texts).

%% path_node_text(+Node, -Text)
%  Для действующего вещества и фермента — русское название, иначе — сам атом.
path_node_text(Node, Text) :-
    (   active_ingredient(Node, Name, _, _)
    ->  Text = Name
    ;   enzyme(Node, Name, _)
    ->  Text = Name
    ;   format(atom(Text), '~w', [Node])
    ).

%% indirect_effect(+A, +B, -Path)
%  Косвенное влияние: A ингибирует фермент, через который метаболизируется B,
%  либо цепочка продолжается через промежуточный препарат. Path — чередование
%  «вещество, фермент, вещество, ...»; начинается и заканчивается веществом,
%  например [ketoconazole, cyp3a4, simvastatin].
indirect_effect(A, B, Path) :-
    inhibits(A, _),
    indirect_effect_(A, B, [A], 0, none, Path).

%% indirect_effect_(+Node, -Target, +Visited, +Depth, +PrevEnzyme, -Path)
%  Базовый случай: прямая цепочка из одного ферментного шага.
%  Рекурсивный шаг: от достигнутого препарата цепочка продолжается через
%  следующий ингибируемый им фермент. Visited исключает повторные узлы,
%  Depth ограничен max_indirect_depth/1, PrevEnzyme запрещает второй шаг
%  подряд по тому же ферменту: вещество, одновременно являющееся субстратом
%  и ингибитором одного фермента, иначе порождает пинг-понг
%  «вещество -> фермент -> вещество -> тот же фермент -> ...» без новой
%  фармакологической информации.
indirect_effect_(Node, Target, Visited, Depth, Prev, [Node, Enzyme, Target]) :-
    max_indirect_depth(MaxDepth),
    Depth < MaxDepth,
    inhibits(Node, Enzyme),
    Enzyme \== Prev,
    metabolized_by(Target, Enzyme),
    Target \== Node,
    \+ memberchk(Target, Visited).

indirect_effect_(Node, Target, Visited, Depth, Prev, [Node, Enzyme|Rest]) :-
    max_indirect_depth(MaxDepth),
    Depth < MaxDepth,
    inhibits(Node, Enzyme),
    Enzyme \== Prev,
    metabolized_by(Next, Enzyme),
    Next \== Node,
    Next \== Target,
    \+ memberchk(Next, Visited),
    NextDepth is Depth + 1,
    indirect_effect_(Next, Target, [Next|Visited], NextDepth, Enzyme, Rest).
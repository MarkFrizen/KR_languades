%% knowledge.pl — база знаний предметной области
%%
%% Информационная система проверки лекарственных взаимодействий.
%% Содержит только декларативные факты; правила вывода размещаются в rules.pl
%% (задача 2 и далее) и подключают этот файл через consult/1.
%%
%% Схемы предикатов:
%%   active_ingredient(Id, Name, Group, Mechanism)
%%   drug(Id, TradeName, IngredientId, Form, DosageMg)
%%   disease(IcdCode, Name)
%%   side_effect(Id, Description, Frequency, Severity)
%%   interaction(A, B, Type, Severity, Mechanism)
%%   contraindicated(IngredientId, IcdCode, Type)
%%   min_age(IngredientId, Age)
%%   enzyme(Id, Name, Kind)
%%   metabolized_by(IngredientId, EnzymeId)
%%   inhibits(IngredientId, EnzymeId)
%%   acts_on(IngredientId, TargetId)
%%   causes(IngredientId, SideEffectId)
%%   food_interaction(IngredientId, Substance, Severity, Mechanism)
%%
%% Единицы DosageMg: миллиграммы для твёрдых форм (tablet, capsule);
%% для инсулина значение 100 — МЕ/мл (поле исторически называется DosageMg).
%% Правила вывода не должны сравнивать дозировки инсулина с дозировками в мг.
%%
%% Перечислимые значения:
%%   severity   : minor | moderate | severe
%%   frequency  : common | rare | occasional
%%   interaction Type : pharmacodynamic | pharmacokinetic
%%   contraindicated Type : absolute | relative
%%   enzyme Kind : enzyme | target | transporter
%%   food Substance : alcohol | grapefruit | dairy
%%
%% Идентификаторы действующих веществ (МНН) — атомы латиницей в нижнем
%% регистре, идентификаторы препаратов — 'D_<МНН>' (в одинарных кавычках,
%% так как начинаются с заглавной буквы), торговые названия — кириллицей.
%%
%% Объём (change expand-knowledge-base): 40 веществ, 62 препарата,
%% 12 заболеваний, 17 записей enzyme/3 (5 ферментов, 11 мишеней,
%% 1 транспортёр), 12 побочных эффектов. Данные носят учебный характер:
%% приведены устоявшиеся учебниковые взаимодействия, а не выписка из
%% инструкций по применению.
% ---------------------------------------------------------------------------
% ДЕЙСТВУЮЩИЕ ВЕЩЕСТВА
% active_ingredient(Id, Название, Группа, МеханизмДействия)
% ---------------------------------------------------------------------------

active_ingredient(warfarin, 'Варфарин', anticoagulant,
    'Антагонист витамина K: угнетает синтез факторов свёртывания II, VII, IX и X').
active_ingredient(aspirin, 'Ацетилсалициловая кислота', nsaid,
    'Необратимый ингибитор циклооксигеназы-1, подавляет синтез тромбоксана A2').
active_ingredient(ibuprofen, 'Ибупрофен', nsaid,
    'Обратимый ингибитор циклооксигеназы-1 и циклооксигеназы-2').
active_ingredient(ketoconazole, 'Кетоконазол', antifungal,
    'Нарушает синтез эргостерола клеточной мембраны грибов; сильный ингибитор CYP3A4').
active_ingredient(simvastatin, 'Симвастатин', statin,
    'Ингибитор ГМГ-КоА-редуктазы, снижает синтез холестерина в печени').
active_ingredient(clarithromycin, 'Кларитромицин', macrolide,
    'Макролидный антибиотик, угнетает синтез белка бактерий; ингибитор CYP3A4').
active_ingredient(metformin, 'Метформин', biguanide,
    'Снижает глюконеогенез в печени и повышает чувствительность тканей к инсулину').
active_ingredient(digoxin, 'Дигоксин', cardiac_glycoside,
    'Ингибитор Na+/K+-АТФазы кардиомиоцитов, повышает силу сердечных сокращений').
active_ingredient(verapamil, 'Верапамил', calcium_channel_blocker,
    'Блокатор медленных кальциевых каналов L-типа; ингибитор CYP3A4').
active_ingredient(paracetamol, 'Парацетамол', analgesic,
    'Анальгетик-антипиретик, преимущественно ингибирует циклооксигеназу в ЦНС').
active_ingredient(amoxicillin, 'Амоксициллин', penicillin,
    'Полусинтетический пенициллин, нарушает синтез клеточной стенки бактерий').
active_ingredient(fluoxetine, 'Флуоксетин', ssri,
    'Селективный ингибитор обратного захвата серотонина; ингибитор CYP2D6').
active_ingredient(tramadol, 'Трамадол', opioid,
    'Агонист опиоидных рецепторов и ингибитор обратного захвата серотонина и норадреналина').
active_ingredient(insulin, 'Инсулин', hormone,
    'Активирует инсулиновые рецепторы, снижает уровень глюкозы крови').
active_ingredient(omeprazole, 'Омепразол', ppi,
    'Необратимо ингибирует H+/K+-АТФазу париетальных клеток желудка').
active_ingredient(clopidogrel, 'Клопидогрел', antiplatelet,
    'Пролекарство: необратимо блокирует P2Y12-рецепторы тромбоцитов после активации CYP2C19').
active_ingredient(amiodarone, 'Амиодарон', antiarrhythmic,
    'Блокирует калиевые, натриевые и кальциевые каналы; удлиняет потенциал действия').
active_ingredient(atorvastatin, 'Аторвастатин', statin,
    'Ингибитор ГМГ-КоА-редуктазы; метаболизируется преимущественно CYP3A4').
active_ingredient(rosuvastatin, 'Розувастатин', statin,
    'Ингибитор ГМГ-КоА-редуктазы; метаболизируется CYP2C9, почти не зависит от CYP3A4').
active_ingredient(enalapril, 'Эналаприл', ace_inhibitor,
    'Пролекарство: ингибирует ангиотензинпревращающий фермент, снижает образование ангиотензина II').
active_ingredient(bisoprolol, 'Бисопролол', beta_blocker,
    'Селективный блокатор β1-адренорецепторов, снижает частоту сердечных сокращений').
active_ingredient(metoprolol, 'Метопролол', beta_blocker,
    'Селективный блокатор β1-адренорецепторов; метаболизируется CYP2D6').
active_ingredient(furosemide, 'Фуросемид', loop_diuretic,
    'Ингибирует Na+/K+/2Cl--котранспортёр в петле Генле, вызывает калийурез').
active_ingredient(spironolactone, 'Спиронолактон', potassium_sparing_diuretic,
    'Антагонист минералокортикоидных рецепторов, задерживает калий').
active_ingredient(ciprofloxacin, 'Ципрофлоксацин', fluoroquinolone,
    'Ингибирует ДНК-гиразу бактерий; ингибитор CYP1A2').
active_ingredient(azithromycin, 'Азитромицин', macrolide,
    'Макролидный антибиотик, угнетает синтез белка бактерий; удлиняет интервал QT').
active_ingredient(doxycycline, 'Доксициклин', tetracycline,
    'Ингибирует 30S-субъединицу рибосом бактерий; образует хелаты с кальцием').
active_ingredient(levothyroxine, 'Левотироксин натрия', thyroid_hormone,
    'Синтетический тироксин (T4), восполняет дефицит гормонов щитовидной железы').
active_ingredient(sertraline, 'Сертралин', ssri,
    'Селективный ингибитор обратного захвата серотонина; умеренный ингибитор CYP2D6').
active_ingredient(diazepam, 'Диазепам', benzodiazepine,
    'Потенцирует действие GABA на ГАМК-A-рецепторы, оказывает анксиолитическое действие').
active_ingredient(phenytoin, 'Фенитоин', anticonvulsant,
    'Блокирует потенциалзависимые натриевые каналы; индуктор CYP3A4 и CYP2C9').
active_ingredient(carbamazepine, 'Карбамазепин', anticonvulsant,
    'Блокирует натриевые каналы; индуктор CYP3A4, ускоряет метаболизм других препаратов').
active_ingredient(valproate, 'Вальпроевая кислота', anticonvulsant,
    'Повышает содержание GABA; ингибирует CYP2C9 и глюкуронидацию').
active_ingredient(prednisolone, 'Преднизолон', glucocorticoid,
    'Синтетический глюкокортикоид, противовоспалительное и иммуносупрессивное действие').
active_ingredient(salbutamol, 'Сальбутамол', beta2_agonist,
    'Селективный агонист β2-адренорецепторов бронхов, бронхолитик').
active_ingredient(theophylline, 'Теофиллин', bronchodilator,
    'Ингибитор фосфодиэстеразы и антагонист аденозиновых рецепторов; узкое терапевтическое окно').
active_ingredient(nifedipine, 'Нифедипин', calcium_channel_blocker,
    'Блокатор кальциевых каналов L-типа дигидропиридинового ряда, расширяет артериолы').
active_ingredient(naproxen, 'Напроксен', nsaid,
    'Неселективный ингибитор циклооксигеназы-1 и циклооксигеназы-2').
active_ingredient(diclofenac, 'Диклофенак', nsaid,
    'Неселективный ингибитор циклооксигеназы; метаболизируется CYP2C9').
active_ingredient(rivaroxaban, 'Ривароксабан', factor_xa_inhibitor,
    'Прямой ингибитор фактора Xa; субстрат CYP3A4 и P-гликопротеина').

% ---------------------------------------------------------------------------
% ПРЕПАРАТЫ
% drug(Id, ТорговоеНазвание, ДействующееВещество, ФормаВыпуска, ДозировкаМг)
% Несколько торговых названий могут содержать одно вещество (дженерики).
% ---------------------------------------------------------------------------

drug('D_warf', 'Варфарин', warfarin, tablet, 2.5).
drug('D_asp', 'Аспирин', aspirin, tablet, 500).
drug('D_cardio', 'Кардиомагнил', aspirin, tablet, 75).
drug('D_keto', 'Кетоконазол', ketoconazole, tablet, 200).
drug('D_simva', 'Симвастатин', simvastatin, tablet, 20).
drug('D_clacid', 'Клацид', clarithromycin, tablet, 500).
drug('D_metf', 'Метформин', metformin, tablet, 500).
drug('D_siofor', 'Сиофор', metformin, tablet, 850).
drug('D_digox', 'Дигоксин', digoxin, tablet, 0.25).
drug('D_verap', 'Верапамил', verapamil, tablet, 80).
drug('D_para', 'Парацетамол', paracetamol, tablet, 500).
drug('D_amox', 'Амоксициллин', amoxicillin, capsule, 500).
drug('D_fluox', 'Флуоксетин', fluoxetine, capsule, 20).
drug('D_tram', 'Трамадол', tramadol, capsule, 50).
drug('D_insul', 'Инсулин', insulin, solution, 100).   % дозировка в МЕ/мл
drug('D_ibu', 'Ибупрофен', ibuprofen, tablet, 400).
drug('D_nurofen', 'Нурофен', ibuprofen, tablet, 200).
drug('D_omez', 'Омепразол', omeprazole, capsule, 20).
drug('D_ultop', 'Ультоп', omeprazole, capsule, 20).
drug('D_clop', 'Плавикс', clopidogrel, tablet, 75).
drug('D_clopid', 'Клопидогрел', clopidogrel, tablet, 75).
drug('D_amio', 'Амиодарон', amiodarone, tablet, 200).
drug('D_cordar', 'Кордарон', amiodarone, tablet, 200).
drug('D_ator', 'Аторис', atorvastatin, tablet, 20).
drug('D_liprimar', 'Липримар', atorvastatin, tablet, 20).
drug('D_rosu', 'Розувастатин', rosuvastatin, tablet, 10).
drug('D_crestor', 'Крестор', rosuvastatin, tablet, 10).
drug('D_enal', 'Эналаприл', enalapril, tablet, 10).
drug('D_enap', 'Энап', enalapril, tablet, 20).
drug('D_biso', 'Бисопролол', bisoprolol, tablet, 5).
drug('D_concor', 'Конкор', bisoprolol, tablet, 10).
drug('D_metop', 'Метопролол', metoprolol, tablet, 50).
drug('D_betaloc', 'Беталок', metoprolol, tablet, 100).
drug('D_furo', 'Фуросемид', furosemide, tablet, 40).
drug('D_lasix', 'Лазикс', furosemide, tablet, 40).
drug('D_spiro', 'Спиронолактон', spironolactone, tablet, 25).
drug('D_verosp', 'Верошпирон', spironolactone, capsule, 50).
drug('D_cipr', 'Ципрофлоксацин', ciprofloxacin, tablet, 500).
drug('D_ciprolet', 'Ципролет', ciprofloxacin, tablet, 500).
drug('D_azit', 'Азитромицин', azithromycin, tablet, 500).
drug('D_sumam', 'Сумамед', azithromycin, tablet, 500).
drug('D_doxy', 'Доксициклин', doxycycline, capsule, 100).
drug('D_unidox', 'Юнидокс', doxycycline, tablet, 100).
drug('D_lthy', 'L-тироксин', levothyroxine, tablet, 50).
drug('D_euthyrox', 'Эутирокс', levothyroxine, tablet, 100).
drug('D_sert', 'Сертралин', sertraline, tablet, 50).
drug('D_zoloft', 'Золофт', sertraline, tablet, 100).
drug('D_diaz', 'Диазепам', diazepam, tablet, 5).
drug('D_relanium', 'Реланиум', diazepam, tablet, 10).
drug('D_phen', 'Фенитоин', phenytoin, tablet, 100).
drug('D_diphenin', 'Дифенин', phenytoin, tablet, 100).
drug('D_carb', 'Карбамазепин', carbamazepine, tablet, 200).
drug('D_finleps', 'Финлепсин', carbamazepine, tablet, 200).
drug('D_valp', 'Вальпроевая кислота', valproate, tablet, 500).
drug('D_konvulex', 'Конвулекс', valproate, capsule, 300).
drug('D_pred', 'Преднизолон', prednisolone, tablet, 5).
drug('D_salb', 'Сальбутамол', salbutamol, solution, 5).   % дозировка в мг/мл
drug('D_ventolin', 'Вентолин', salbutamol, solution, 1).
drug('D_theo', 'Теофиллин', theophylline, tablet, 100).
drug('D_euphyllin', 'Эуфиллин', theophylline, tablet, 150).
drug('D_nifed', 'Нифедипин', nifedipine, tablet, 10).
drug('D_corinfar', 'Коринфар', nifedipine, tablet, 10).
drug('D_napro', 'Напроксен', naproxen, tablet, 250).
drug('D_nalgezin', 'Налгезин', naproxen, tablet, 275).
drug('D_diclo', 'Диклофенак', diclofenac, tablet, 50).
drug('D_voltaren', 'Вольтарен', diclofenac, tablet, 50).
drug('D_rivar', 'Ривароксабан', rivaroxaban, tablet, 20).
drug('D_xarelto', 'Ксарелто', rivaroxaban, tablet, 20).

% ---------------------------------------------------------------------------
% ЗАБОЛЕВАНИЯ
% disease(КодМКБ10, Название)
% ---------------------------------------------------------------------------

disease('K25', 'Язвенная болезнь желудка').
disease('I10', 'Гипертоническая болезнь').
disease('E11', 'Сахарный диабет 2 типа').
disease('J45', 'Бронхиальная астма').
disease('N17', 'Острая почечная недостаточность').
disease('N18', 'Хроническая болезнь почек').
disease('I48', 'Фибрилляция и трепетание предсердий').
disease('I50', 'Хроническая сердечная недостаточность').
disease('K74', 'Цирроз печени').
disease('F32', 'Депрессивный эпизод').
disease('G40', 'Эпилепсия').
disease('D50', 'Железодефицитная анемия').

% ---------------------------------------------------------------------------
% ПОБОЧНЫЕ ЭФФЕКТЫ
% side_effect(Id, Описание, Частота, Тяжесть)
%   Зачем: правило r8 сопоставляет эффекты двух веществ и берёт серьёзность
%   отсюда; те же факты используются как признаки ML-модели. Частота
%   (common/rare/occasional) и тяжесть (minor/moderate/severe) — перечисления
%   из шапки файла.
% ---------------------------------------------------------------------------

side_effect('SE01', 'Кровотечение', common, severe).
side_effect('SE02', 'Рабдомиолиз', rare, severe).
side_effect('SE03', 'Серотониновый синдром', rare, severe).
side_effect('SE04', 'Гипогликемия', common, moderate).
side_effect('SE05', 'Лактоацидоз', rare, severe).
side_effect('SE06', 'Гипокалиемия', common, moderate).
side_effect('SE07', 'Нефротоксичность', occasional, severe).
side_effect('SE08', 'Гепатотоксичность', rare, severe).
side_effect('SE09', 'Удлинение интервала QT', rare, severe).
side_effect('SE10', 'Брадикардия', common, moderate).
side_effect('SE11', 'Артериальная гипотония', common, moderate).
side_effect('SE12', 'Гиперкалиемия', occasional, severe).

% ---------------------------------------------------------------------------
% ВЗАИМООТНОШЕНИЯ ПРЕПАРАТОВ (явно заданные)
% interaction(ВеществоA, ВеществоB, Тип, Тяжесть, Механизм)
% Пара записывается в каноническом порядке A @< B (алфавитный порядок атомов).
% Пары, выводимые правилом r2 (ингибирование фермента), здесь не дублируются:
% они получаются прямым выводом из metabolized_by/2 и inhibits/2.
% ---------------------------------------------------------------------------

interaction(aspirin, warfarin, pharmacodynamic, severe,
    'Суммарное угнетение свёртывания крови: антикоагулянт плюс антиагрегант').
interaction(ibuprofen, warfarin, pharmacodynamic, moderate,
    'НПВС повреждает слизистую желудка и угнетает агрегацию тромбоцитов').
interaction(fluoxetine, tramadol, pharmacodynamic, severe,
    'Серотониновый синдром: оба препарата усиливают серотонинергическую передачу').
interaction(digoxin, verapamil, pharmacokinetic, moderate,
    'Верапамил ингибирует P-гликопротеин и снижает почечную экскрецию дигоксина, повышая его концентрацию').
interaction(amiodarone, digoxin, pharmacokinetic, severe,
    'Амиодарон ингибирует P-гликопротеин, концентрация дигоксина растёт').
interaction(digoxin, furosemide, pharmacodynamic, moderate,
    'Гипокалиемия на фоне диуретика усиливает токсичность сердечных гликозидов').
interaction(enalapril, spironolactone, pharmacodynamic, moderate,
    'Оба препарата задерживают калий, риск гиперкалиемии').
interaction(amiodarone, azithromycin, pharmacodynamic, severe,
    'Суммарное удлинение интервала QT, риск желудочковых аритмий').
interaction(amiodarone, ciprofloxacin, pharmacodynamic, severe,
    'Суммарное удлинение интервала QT, риск желудочковых аритмий').
interaction(azithromycin, ciprofloxacin, pharmacodynamic, moderate,
    'Суммарное удлинение интервала QT').
interaction(bisoprolol, verapamil, pharmacodynamic, severe,
    'Брадикардия и угнетение атриовентрикулярной проводимости').
interaction(metoprolol, verapamil, pharmacodynamic, moderate,
    'Брадикардия и снижение сократимости миокарда').
interaction(bisoprolol, nifedipine, pharmacodynamic, moderate,
    'Суммарное снижение артериального давления').
interaction(aspirin, prednisolone, pharmacodynamic, moderate,
    'Глюкокортикоид повышает риск изъязвления и кровотечения желудка').
interaction(prednisolone, warfarin, pharmacodynamic, moderate,
    'Глюкокортикоид усиливает антикоагулянтный эффект и риск кровотечения').
interaction(carbamazepine, warfarin, pharmacokinetic, moderate,
    'Индукция CYP3A4 ускоряет метаболизм варфарина, эффект ослабляется').
interaction(phenytoin, warfarin, pharmacokinetic, moderate,
    'Индукция CYP2C9 ускоряет метаболизм варфарина').
interaction(levothyroxine, warfarin, pharmacodynamic, moderate,
    'Тироксин усиливает эффект антикоагулянта').
interaction(doxycycline, warfarin, pharmacodynamic, moderate,
    'Антибиотик подавляет микрофлору, синтезирующую витамин K, эффект варфарина растёт').
interaction(aspirin, clopidogrel, pharmacodynamic, moderate,
    'Двойная антиагрегантная терапия повышает риск кровотечения').
interaction(aspirin, naproxen, pharmacodynamic, moderate,
    'Два НПВС: суммарное повреждение слизистой желудка и угнетение агрегации').
interaction(diclofenac, warfarin, pharmacodynamic, moderate,
    'НПВС усиливает антикоагулянтное действие и повреждает слизистую желудка').
interaction(naproxen, warfarin, pharmacodynamic, moderate,
    'НПВС усиливает антикоагулянтное действие и риск кровотечения').
interaction(aspirin, sertraline, pharmacodynamic, moderate,
    'СИОЗС нарушает функцию тромбоцитов, усиливая риск кровотечения на фоне антиагреганта').
interaction(aspirin, fluoxetine, pharmacodynamic, moderate,
    'СИОЗС нарушает функцию тромбоцитов, усиливая риск кровотечения на фоне антиагреганта').
interaction(aspirin, rivaroxaban, pharmacodynamic, severe,
    'Антикоагулянт плюс антиагрегант: высокий риск кровотечения').
interaction(diazepam, tramadol, pharmacodynamic, severe,
    'Суммарное угнетение ЦНС и дыхания').
interaction(furosemide, ibuprofen, pharmacodynamic, moderate,
    'НПВС снижает диуретический эффект и повышает риск повреждения почек').
interaction(enalapril, ibuprofen, pharmacodynamic, moderate,
    'НПВС ослабляет гипотензивный эффект и повышает риск гиперкалиемии').
interaction(bisoprolol, salbutamol, pharmacodynamic, moderate,
    'Бета-блокатор ослабляет бронхолитическое действие агониста β2-рецепторов').
interaction(ibuprofen, prednisolone, pharmacodynamic, moderate,
    'Суммарное ульцерогенное действие на слизистую желудка').
interaction(levothyroxine, omeprazole, pharmacokinetic, moderate,
    'Снижение кислотности желудка уменьшает всасывание левотироксина').

% ПРОТИВОПОКАЗАНИЯ
% contraindicated(Вещество, КодМКБ10, Тип: absolute | relative)
% ---------------------------------------------------------------------------

contraindicated(aspirin, 'K25', absolute).
contraindicated(ibuprofen, 'K25', relative).
contraindicated(metformin, 'N17', absolute).
contraindicated(aspirin, 'J45', relative).
contraindicated(naproxen, 'K25', relative).
contraindicated(diclofenac, 'K25', relative).
contraindicated(diclofenac, 'N18', relative).
contraindicated(ibuprofen, 'N18', relative).
contraindicated(naproxen, 'N18', relative).
contraindicated(metformin, 'N18', absolute).
contraindicated(spironolactone, 'N18', relative).
contraindicated(spironolactone, 'N17', relative).
contraindicated(enalapril, 'N18', relative).
contraindicated(bisoprolol, 'J45', relative).
contraindicated(metoprolol, 'J45', relative).
contraindicated(ibuprofen, 'I50', relative).
contraindicated(naproxen, 'I50', relative).
contraindicated(verapamil, 'I50', relative).
contraindicated(nifedipine, 'I50', relative).
contraindicated(carbamazepine, 'K74', relative).
contraindicated(valproate, 'K74', absolute).
contraindicated(paracetamol, 'K74', relative).
contraindicated(metformin, 'K74', relative).
contraindicated(rivaroxaban, 'K74', relative).
contraindicated(rivaroxaban, 'N18', relative).
contraindicated(ibuprofen, 'I10', relative).
contraindicated(prednisolone, 'E11', relative).
contraindicated(verapamil, 'I48', relative).
contraindicated(tramadol, 'F32', relative).
contraindicated(tramadol, 'G40', relative).
contraindicated(aspirin, 'D50', relative).

% ---------------------------------------------------------------------------
% ВОЗРАСТНЫЕ ОГРАНИЧЕНИЯ
% min_age(Вещество, МинимальныйВозрастЛет)
% ---------------------------------------------------------------------------

min_age(aspirin, 12).
min_age(tramadol, 12).
min_age(ibuprofen, 12).
min_age(naproxen, 12).
min_age(diclofenac, 12).
min_age(ciprofloxacin, 18).
min_age(doxycycline, 8).
min_age(sertraline, 18).

% ---------------------------------------------------------------------------
% ФЕРМЕНТЫ, МИШЕНИ, ТРАНСПОРТЁРЫ
% enzyme(Id, Название, Вид: enzyme | target | transporter)
%   Зачем: ферменты нужны правилу r2 (ингибитор + метаболизируемый препарат),
%   мишени — правилу r3 (общая точка приложения), транспортёры участвуют в тех
%   же правилах через ингибирование P-гликопротеина. Поле Kind разделяет три
%   вида сущностей и определяет оформление узлов в семантической сети и классы
%   в онтологии.
% ---------------------------------------------------------------------------

enzyme(cyp3a4, 'CYP3A4', enzyme).
enzyme(cyp2c9, 'CYP2C9', enzyme).
enzyme(cyp2d6, 'CYP2D6', enzyme).
enzyme(cyp2c19, 'CYP2C19', enzyme).
enzyme(cyp1a2, 'CYP1A2', enzyme).
enzyme(cox1, 'COX-1', target).
enzyme(vkorc1, 'VKORC1', target).
enzyme(beta1, 'β1-адренорецептор', target).
enzyme(calcium_l, 'L-кальциевый канал', target).
enzyme(na_k_atpase, 'Na+/K+-АТФаза', target).
enzyme(nkcc2, 'NKCC2', target).
enzyme(mr, 'Минералокортикоидный рецептор', target).
enzyme(fxa, 'Фактор Xa', target).
enzyme(ace, 'Ангиотензинпревращающий фермент', target).
enzyme(herg, 'hERG-калиевый канал', target).
enzyme(sert, 'Серотониновый транспортёр', target).
enzyme(pgp, 'P-гликопротеин', transporter).

% ---------------------------------------------------------------------------
% МЕТАБОЛИЗМ
% metabolized_by(Вещество, Фермент)
% ---------------------------------------------------------------------------

metabolized_by(simvastatin, cyp3a4).
metabolized_by(atorvastatin, cyp3a4).
metabolized_by(nifedipine, cyp3a4).
metabolized_by(verapamil, cyp3a4).
metabolized_by(prednisolone, cyp3a4).
metabolized_by(rivaroxaban, cyp3a4).
metabolized_by(diazepam, cyp3a4).
metabolized_by(spironolactone, cyp3a4).
metabolized_by(ketoconazole, cyp3a4).
metabolized_by(clarithromycin, cyp3a4).
metabolized_by(carbamazepine, cyp3a4).
metabolized_by(amiodarone, cyp3a4).
metabolized_by(azithromycin, cyp3a4).
metabolized_by(omeprazole, cyp3a4).
metabolized_by(bisoprolol, cyp3a4).
metabolized_by(warfarin, cyp3a4).
metabolized_by(warfarin, cyp2c9).
metabolized_by(diclofenac, cyp2c9).
metabolized_by(rosuvastatin, cyp2c9).
metabolized_by(phenytoin, cyp2c9).
metabolized_by(naproxen, cyp2c9).
metabolized_by(fluoxetine, cyp2d6).
metabolized_by(tramadol, cyp2d6).
metabolized_by(metoprolol, cyp2d6).
metabolized_by(sertraline, cyp2d6).
metabolized_by(omeprazole, cyp2c19).
metabolized_by(clopidogrel, cyp2c19).
metabolized_by(diazepam, cyp2c19).
metabolized_by(sertraline, cyp2c19).
metabolized_by(theophylline, cyp1a2).

% ---------------------------------------------------------------------------
% ИНГИБИРОВАНИЕ ФЕРМЕНТОВ И ТРАНСПОРТЁРОВ
% inhibits(Вещество, Фермент)
% ---------------------------------------------------------------------------

inhibits(ketoconazole, cyp3a4).
inhibits(clarithromycin, cyp3a4).
inhibits(fluoxetine, cyp2d6).
inhibits(verapamil, cyp3a4).
inhibits(amiodarone, cyp3a4).
inhibits(amiodarone, cyp2c9).
inhibits(amiodarone, pgp).
inhibits(omeprazole, cyp2c19).
inhibits(omeprazole, cyp2c9).
inhibits(ciprofloxacin, cyp1a2).
inhibits(azithromycin, cyp3a4).
inhibits(sertraline, cyp2d6).
inhibits(valproate, cyp2c9).
inhibits(ketoconazole, pgp).
inhibits(clarithromycin, pgp).
inhibits(verapamil, pgp).
inhibits(fluoxetine, cyp2c19).
inhibits(sertraline, cyp2c19).
inhibits(azithromycin, pgp).
inhibits(ciprofloxacin, cyp3a4).

% ---------------------------------------------------------------------------
% ТОЧКИ ПРИЛОЖЕНИЯ
% acts_on(Вещество, Мишень)
% ---------------------------------------------------------------------------

acts_on(aspirin, cox1).
acts_on(ibuprofen, cox1).
acts_on(naproxen, cox1).
acts_on(diclofenac, cox1).
acts_on(warfarin, vkorc1).
acts_on(bisoprolol, beta1).
acts_on(metoprolol, beta1).
acts_on(verapamil, calcium_l).
acts_on(nifedipine, calcium_l).
acts_on(digoxin, na_k_atpase).
acts_on(furosemide, nkcc2).
acts_on(spironolactone, mr).
acts_on(rivaroxaban, fxa).
acts_on(enalapril, ace).
acts_on(amiodarone, herg).
acts_on(fluoxetine, sert).
acts_on(sertraline, sert).

% ---------------------------------------------------------------------------
% ПРИЧИННО-СЛЕДСТВЕННЫЕ СВЯЗИ: ВЕЩЕСТВО -> ПОБОЧНЫЙ ЭФФЕКТ
% causes(Вещество, ПобочныйЭффект)
% ---------------------------------------------------------------------------

causes(warfarin, 'SE01').
causes(aspirin, 'SE01').
causes(naproxen, 'SE01').
causes(ibuprofen, 'SE07').
causes(diclofenac, 'SE07').
causes(simvastatin, 'SE02').
causes(atorvastatin, 'SE02').
causes(rosuvastatin, 'SE02').
causes(fluoxetine, 'SE03').
causes(sertraline, 'SE03').
causes(tramadol, 'SE03').
causes(insulin, 'SE04').
causes(metformin, 'SE05').
causes(furosemide, 'SE06').
causes(valproate, 'SE08').
causes(amiodarone, 'SE09').
causes(azithromycin, 'SE09').
causes(ciprofloxacin, 'SE09').
causes(bisoprolol, 'SE10').
causes(metoprolol, 'SE10').
causes(verapamil, 'SE10').
causes(nifedipine, 'SE11').
causes(enalapril, 'SE11').
causes(spironolactone, 'SE12').
causes(enalapril, 'SE12').

% ---------------------------------------------------------------------------
% ПИЩЕВЫЕ ВЗАИМОДЕЙСТВИЯ
% food_interaction(Вещество, ПищевоеВещество, Тяжесть, Механизм)
% ---------------------------------------------------------------------------

food_interaction(metformin, alcohol, severe,
    'Риск лактоацидоза на фоне употребления алкоголя').
food_interaction(tramadol, alcohol, severe,
    'Угнетение ЦНС и дыхания, усиление седативного эффекта').
food_interaction(simvastatin, grapefruit, moderate,
    'Грейпфрут ингибирует кишечный CYP3A4, концентрация статина растёт').
food_interaction(atorvastatin, grapefruit, moderate,
    'Грейпфрут ингибирует кишечный CYP3A4, концентрация статина растёт').
food_interaction(nifedipine, grapefruit, moderate,
    'Грейпфрут ингибирует кишечный CYP3A4, концентрация нифедипина растёт').
food_interaction(diazepam, alcohol, severe,
    'Суммарное угнетение ЦНС, риск дыхательной депрессии').
food_interaction(warfarin, alcohol, moderate,
    'Алкоголь изменяет метаболизм варфарина и повышает риск кровотечения').
food_interaction(doxycycline, dairy, moderate,
    'Кальций молочных продуктов образует невсасывающиеся хелаты с доксициклином').
food_interaction(levothyroxine, dairy, moderate,
    'Кальций снижает всасывание левотироксина в желудочно-кишечном тракте').
food_interaction(theophylline, alcohol, moderate,
    'Алкоголь усиливает побочные эффекты теофиллина со стороны ЦНС').
# «Зомби»: сценарий для чтения человеком

Радиоадаптация рассказа Элиезера Юдковски с согласованными правками перевода от 30 ноября 2026 года. Оригинал: https://www.lesswrong.com/posts/fsDz6HieZJBu54Yes/zombies-the-movie . Основа русского перевода: https://samlib.ru/i/izgarshew_k_m/zombi.shtml (gest-hds). Пояснительное предисловие сохранено без первого абзаца о переводчике; его нет в английском оригинале.

## Как читать

- 96 блоков и 11 ролей. Блок 002 (первый абзац о переводчике) удалён; остальные ID сохранены для сопоставления с кэшем. Номера и названия ролей не произносить.
- Ударения обозначены Unicode U+0301 после ударной гласной: «у́хе», «ухе́». Буква ё сохранена. IPA полностью убрана; плюсы не используются. Одинаковые ударения передаются человеку и движку.
- Перед каждой репликой одна строка: `[теги ElevenLabs] /актёрская ремарка/`. Ремарка между косыми чертами — инструкция человеку, не IPA и не произносимый текст. Английские теги задают ту же интонацию для ElevenLabs. Это подсказки модели, не гарантированные команды; полная запись новой версии ещё не проверена. Пробу Unicode-ударений «в у́хе сережка, в ухе́ картошка» пользователь подтвердил как правильную на George / eleven_v4 / ru.
- Эмоция меняется по репликам: настоящая паника, растерянность и неуверенность не заменяются общей невозмутимостью. Рассказчик обычно сдержан; Деннетт уверен; у остальных возможны срывы. Юмор не требует постоянного смеха.
- В репликах 050 и 085 смена подачи отмечена внутри текста; не произносить ремарку в фигурных скобках.

## Машинная версия

Рядом `script-elevenlabs.json`: модель `eleven_v4`, язык `ru`. Для каждой реплики значение `segments[].text` — именно текст для поля `text` запроса TTS: теги и русские слова с Unicode-ударениями U+0301, без IPA. JSON-контейнер, номера, роли и эти пояснения в синтез не передавать. Текущий состав голосов сохранён в `video-inputs/cast.json`; файл сценария сам по себе не полный HTTP-запрос. Эта редакция озвучена в аудио ElevenLabs v4 и видео V2: 21 изменённая реплика синтезирована заново, 75 взяты из кэша. В видео 16 кадров, включая настоящие портреты философов и два разных снимка Нью-Йорка, и метка https://github.com/anatolix/narrator/. Декодирование, субтитры и синхронизация проверены; полное прослушивание пользователем ещё не подтверждено. [Новая версия на Яндекс Диске](https://disk.yandex.ru/client/disk/Juno/zombies%20V2.1). В V2.1 монтажом убраны повторные «Итак» (№10) и «Да» (№48), без изменения текста и нового синтеза. Аудио v3 и видео V1/V2 сохранены отдельно.

![Кадр 01 — Вступление: сознание и обычный мир](images/01-prologue.jpg)

<details>
<summary>Кадр 01 — Вступление: сознание и обычный мир · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. An elegant quiet still life on a desk overlooking an ordinary New York street at twilight: a red apple, white coffee cup, a small anatomically accurate brain model beside a normal mirror reflecting the apple. Philosophical visual metaphor for qualia and physical reality, not a scientific diagram. Everyday objects, grounded materials, deep perspective, evocative and mysterious but not horror. No people or philosophers in this establishing shot.</pre>

Референсы: нет.

</details>

> 001 **РАССКАЗЧИК** · [measured] /Чётко объявить название и автора, без театрального нажима./

Зо́мби. Расска́з Элие́зера Юдко́вски. Радиопостано́вка.

> 003 **РАССКАЗЧИК** · [conversational] /Обратиться к слушателю просто и дружелюбно./

Примеча́ния для тех, кто не в те́ме.

![Предисловие — Философский зомби](images/intro-04-philosophical-zombie.jpg)

<details>
<summary>Предисловие — Философский зомби · промпт иллюстрации</summary>

**Не озвучивать.** Переключение в начале №004. Точный промпт:

<pre>Cinematic philosophical science illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm amber practical light, subtle film grain. Use the attached illustration ONLY for palette and painted visual style. One coherent composition, no split panels, no collage, no captions, no lettering, no logos or watermarks. This is a conceptual metaphor, not supernatural horror. Two physically indistinguishable ordinary adult men sitting facing each other at a small cafe table, both making the same natural human conversational gesture, perfectly normal healthy faces, clothing and expressions, two identical cups of coffee. Neither looks robotic, vacant, undead or sinister. Their outward behavior gives no clue at all whether subjective experience is present. Show their full matching human appearance without thought bubbles, glowing heads or brains.</pre>

Референс стиля: [вступительный кадр](images/01-prologue.jpg).

</details>

> 004 **РАССКАЗЧИК** · [explaining] /Внятно объяснять; противопоставить внешнее подобие и отсутствие субъективного опыта./

Филосо́фский зо́мби — гипотети́ческое существо́, физи́чески и поведе́нчески во всём подо́бное челове́ку, но лишённое субъекти́вного о́пыта. Есте́ственно, ввиду́ поведе́нческого подо́бия челове́ку оно́ бу́дет утвержда́ть, что субъекти́вный о́пыт у него́ есть.

![Предисловие — Эпифеномен](images/intro-05-epiphenomenon.jpg)

<details>
<summary>Предисловие — Эпифеномен · промпт иллюстрации</summary>

**Не озвучивать.** Переключение в начале №005. Точный промпт:

<pre>Cinematic philosophical science illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm amber practical light, subtle film grain. Use the attached illustration ONLY for palette and painted visual style. One coherent composition, no split panels, no collage, no captions, no lettering, no logos or watermarks. This is a conceptual metaphor, not supernatural horror. Close view of a large beautiful brass clockwork mechanism under a warm lamp casting a crisp intricate shadow on a cool teal wall. The gears visibly determine the shadow, but the shadow cannot push the physical gears back. Make this one-way causal relationship readable through physical composition alone, no arrows, no diagrams. Detailed interlocking gears in foreground, large corresponding immaterial shadow behind.</pre>

Референс стиля: [вступительный кадр](images/01-prologue.jpg).

</details>

> 005 **РАССКАЗЧИК** · [explaining] /Размеренно; выделить отсутствие обратного влияния, затем вопрос о доказательстве./

Эпифено́мен — явле́ние, подверга́ющееся возде́йствиям други́х явле́ний, но не ока́зывающее в отве́т на них никако́го влия́ния. Дискуссио́нным вопро́сом явля́ется, мо́жно ли тогда́ вообще́ доказа́ть существова́ние эпифено́мена. Не́которые сторо́нники конце́пции филосо́фского зо́мби предполага́ют эпифеномена́льность созна́ния.

![Предисловие — Квалиа](images/intro-06-qualia.jpg)

<details>
<summary>Предисловие — Квалиа · промпт иллюстрации</summary>

**Не озвучивать.** Переключение в начале №006. Точный промпт:

<pre>Cinematic philosophical science illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm amber practical light, subtle film grain. Use the attached illustration ONLY for palette and painted visual style. One coherent composition, no split panels, no collage, no captions, no lettering, no logos or watermarks. This is a conceptual metaphor, not supernatural horror. Intimate first-person view across a wooden cafe table: one human hand holds a glossy vivid red apple, the other rests next to a steaming cup of black coffee. Strong tactile detail in the apple skin, human fingertips, warm ceramic and visible coffee steam, rich subjective sensory atmosphere. Red color and coffee flavor evoke qualities of lived experience. No brains, no labels, no symbols, no text.</pre>

Референс стиля: [вступительный кадр](images/01-prologue.jpg).

</details>

> 006 **РАССКАЗЧИК** · [explaining] /Кратко и ясно; примеры боли, вкуса кофе и красного цвета./

Ква́лиа — субъекти́вные ка́чества пережива́ний: как ощуща́ется боль, вкус ко́фе и́ли кра́сный цвет.

![Дэвид Чалмерс — настоящая фотография](images/intro-07-chalmers-photo.jpg)

**Не озвучивать.** Настоящая фотография, не генерация. Фото с личного сайта Дэвида Чалмерса; автор на странице не указан. [Источник](https://consc.net/). Лицензия на странице явно не указана. Переключение в начале №007.

> 007 **РАССКАЗЧИК** · [matter-of-fact] /Представить участника спора, без насмешки./

Дэ́вид Ча́лмерс — фило́соф, отста́ивающий конце́пцию филосо́фского зо́мби и исследу́ющий пробле́му ква́лиа.

![Дэниел Деннетт — настоящая фотография](images/intro-08-dennett-photo.jpg)

**Не озвучивать.** Настоящая фотография, не генерация. Фото: Alonso Nichols / Tufts Now. [Источник](https://now.tufts.edu/2024/05/14/sign-great-mentor-appreciation-daniel-dennett). Лицензия на странице явно не указана. Переключение в начале №008.

> 008 **РАССКАЗЧИК** · [matter-of-fact] /Та же спокойная справочная подача; подчеркнуть неотделимость сознания./

Дэ́ниел Де́ннетт — фило́соф-редукциони́ст, счита́ющий поня́тия ква́лиа и филосо́фского зо́мби не осо́бо осмы́сленными в нау́чной пра́ктике и полага́ющий созна́ние неотдели́мым от физи́ческого поведе́ния те́ла и мо́зга.

![Предисловие — Редукционизм](images/intro-09-reductionism.jpg)

<details>
<summary>Предисловие — Редукционизм · промпт иллюстрации</summary>

**Не озвучивать.** Переключение в начале №009. Точный промпт:

<pre>Cinematic philosophical science illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm amber practical light, subtle film grain. Use the attached illustration ONLY for palette and painted visual style. One coherent composition, no split panels, no collage, no captions, no lettering, no logos or watermarks. This is a conceptual metaphor, not supernatural horror. A single coherent scientific visualization: an ordinary ceramic coffee cup on a table, its left side realistically intact while its right edge smoothly reveals a magnified structure of tiny linked atoms and molecules, maintaining the overall shape and continuity of the cup. Everyday object and microscopic physical constituents are clearly the same thing at different scales, not an explosion, no magic. Restrained elegant educational visual metaphor, fine luminous molecular connections on a dark teal background, warm coffee light.</pre>

Референс стиля: [вступительный кадр](images/01-prologue.jpg).

</details>

> 009 **РАССКАЗЧИК** · [explaining] /Не торопить определения; бытовые примеры легче, вывод отчётливее./

Редукциони́зм — филосо́фия, полага́ющая, что сло́жные поня́тия своди́мы к комбина́циям просты́х. Мы для бытово́й лёгкости говори́м о ча́шке ко́фе, облака́х, Интерне́те, поли́тике и́ли свобо́де, но в реа́льности э́то лишь комбина́ции ква́нтов и́ли отноше́ния ме́жду ни́ми. Как нетру́дно поня́ть, сторо́нники иде́и филосо́фского зо́мби не согла́сны с редукциони́змом, полага́я челове́ческое созна́ние чем-то отделённым от материа́льной де́ятельности мо́зга.

> 010 **РАССКАЗЧИК** · [anticipatory] /Короткая пауза после «Итак», переход от предисловия к действию./

Ита́к. Начина́ем.

![Кадр 02 — Военное совещание](images/02-briefing.jpg)

<details>
<summary>Кадр 02 — Военное совещание · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller film still, landscape 16:9. Wide view of a windowless concrete military briefing room, cool teal shadows and warm desk lamps, subtle film grain, realistic painted graphic-novel finish. A heavyset older clean-shaven general with close-cropped silver hair sits at the head of a long dark table, olive green uniform and brass stars. At left a lean colonel with sandy short hair and a thin moustache in olive uniform looks deeply worried, at right a younger dark-haired clean-shaven captain in the same uniform looks puzzled. A slender bespectacled scientist with unruly grey hair and a white lab coat sits at the far end. Blank folders and coffee cups, large wall screen showing an ordinary peaceful New York street. They treat perfectly normal civilian life as a terrifying catastrophe. Believable anatomy, restrained serious acting, coherent faces, cinematic lighting, no zombies as monsters, no wounds, no gore, no captions, no text, no logos, no watermark. One single full-frame composition, not a collage. Establish the room and these four characters for reuse in later shots.</pre>

Референсы: нет.

</details>

> 011 **РАССКАЗЧИК** · [serious] /Нарисовать строгую обстановку военного совещания./

В ка́дре появля́ется гру́ппа серьёзных вое́нных офице́ров в унифо́рме. Во главе́ стола́ сиди́т ста́рший, гру́зный мужчи́на — генера́л Фред.

> 012 **ГЕНЕРАЛ ФРЕД** · [grave] /Тревожная сводка; перед «зомби» замяться, затем произнести тяжело./

Сообще́ния подтвержда́ются. Нью-Йорк заполони́ли... зо́мби.

> 013 **ПОЛКОВНИК ТОДД** · [alarmed] /Резкое испуганное «Опять?»; дальше возмущённое недоверие, быстрее./

Опя́ть? Но вторже́ние зо́мби уже́ бы́ло два́дцать во́семь дней наза́д!

> 014 **ГЕНЕРАЛ ФРЕД** · [hesitant] [worried] /Трудно подобрать слова; паузы — от тревоги, а не для комического эффекта./

Э́ти зо́мби... они́ други́е. Они́... филосо́фские зо́мби.

> 015 **КАПИТАН МАД** · [concerned] /Проверяет знакомую угрозу; вопрос искренний и напряжённый./

Они́ в я́рости на всех броса́ются и куса́ют?

> 016 **ПОЛКОВНИК ТОДД** · [worried] /Предполагает худшее, спрашивает с опаской./

Они́ потеря́ли спосо́бность рассужда́ть?

> 017 **ГЕНЕРАЛ ФРЕД** · [grave] /Уверенно объясняет ужасную для него новость; выделить «нет сознания»./

Нет. Они́ веду́т себя́ в то́чности как мы, но у них нет созна́ния.

> 018 **РАССКАЗЧИК** · [quietly] /Тише; дать тишине повиснуть после фразы./

Над столо́м воцаря́ется тишина́.

> 019 **ПОЛКОВНИК ТОДД** · [fearful] [whispers] /Выдохнуть в настоящем ужасе, почти молитва./

Бо́же ми́лостивый.

![Кадр 03 — Никогда не видел ничего настолько обычного](images/03-normal-city.jpg)

<details>
<summary>Кадр 03 — Никогда не видел ничего настолько обычного · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. Use the attached illustration ONLY as a visual-style reference, not its military characters. Show a peaceful contemporary New York park and street in one wide plausible view: laughing university students on a bench, a couple holding hands walking past, pavement cafe diners and a garbage truck on the adjoining street. Absolutely ordinary life, no panic, no violence, no monsters, no soldiers. Afternoon sunshine with cool shadows. This is the supposedly terrifying evidence of an outbreak, but nothing visibly wrong is happening.</pre>

Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 020 **РАССКАЗЧИК** · [measured] /Нейтральная смена действия./

Генера́л Фред подхо́дит к большо́му экра́ну.

> 021 **ГЕНЕРАЛ ФРЕД** · [serious] /Деловой показ исходной обстановки./

Таки́м был Нью-Йорк две неде́ли наза́д.

> 022 **РАССКАЗЧИК** · [matter-of-fact] /Описать обычную жизнь без тревоги в собственном голосе./

На экра́не ви́дно у́лицы с то́лпами люде́й: лю́ди сидя́т в рестора́нах, мусорово́з забира́ет му́сор.

> 023 **ГЕНЕРАЛ ФРЕД** · [grave] /Мрачное предъявление якобы страшного доказательства./

А э́то Нью-Йорк сейча́с.

![Кадр 03б — Нью-Йорк сейчас: всё так же обыденно](images/03b-normal-city-now.jpg)

<details>
<summary>Кадр 03б — Нью-Йорк сейчас · промпт иллюстрации</summary>

**Не озвучивать.** Переключение в начале реплики №024 («Изображение меняется…»). Точный промпт:

<pre>Create a genuinely NEW photograph-like cinematic illustration of the SAME New York neighborhood TWO WEEKS AFTER the supplied reference. Retain the recognizable buildings, park railings, street layout and painted graphic-novel visual style, teal shadows and warm afternoon light. DO NOT preserve any pedestrian, pose, grouping, clothing, vehicle or their screen positions from the reference. Every person is new. This is not a small edit or a near-duplicate composition.
Change the viewpoint substantially: photograph from across the street, about 15 metres to the right of the original viewpoint, looking diagonally toward the park and a subway staircase. Put a busy ordinary group of commuters descending into the subway in the LEFT foreground. In the RIGHT middle distance place three laughing university students walking together along the park path, not sitting in the original people's positions. Put a different couple holding hands well back near the park gate, smaller in frame. Keep the centre foreground mostly open sidewalk with a bicycle locked to a post. The cafe now has different customers at different tables. Replace all original cars and trucks with a blue city bus farther down the street and a white delivery van. No garbage truck in its old position. Different shadows and cloud positions, consistent season and normal daytime.
All people look alive, healthy and ordinary. Philosophical zombies are outwardly indistinguishable from humans: NO undead, robot expressions, menace, panic, disaster, destruction, soldiers or monsters. The only continuity is the location and entirely ordinary quality of daily life. Preserve the narrative cues of subway commuters, laughing students and a couple holding hands, but NOT the reference's people or their arrangement. One coherent wide landscape 16:9 image, realistic painted cinematic graphic-novel finish. No split-screen, collage, captions, readable text, watermarks or before/after labels.</pre>

Референс: [первый кадр Нью-Йорка](images/03-normal-city.jpg). Тот же район через две недели: новый ракурс, другие люди, одежда, транспорт и расположение прохожих.

</details>

> 024 **РАССКАЗЧИК** · [matter-of-fact] /Снова обыкновенная жизнь; не подсказывать слушателю шутку./

Изображе́ние меня́ется, пока́зывая толпу́ в метрополите́не, смею́щихся студе́нтов в па́рке, па́ру, иду́щую держа́сь за ру́ки.

> 025 **ПОЛКОВНИК ТОДД** · [fearful] /Испуганное осознание: ситуация действительно кажется хуже./

Э́то ху́же, чем я ду́мал.

> 026 **КАПИТАН МАД** · [uncertain] /Осторожное недоумение; не понимает, что именно страшно./

А как и́менно вы э́то определи́ли?

> 027 **ПОЛКОВНИК ТОДД** · [shaken] /Потрясённо, тише; «чудовищно обыденного» звучит как страшный диагноз./

Никогда́ не ви́дел ничего́ насто́лько чудо́вищно обы́денного.

![Кадр 04 — Доклад об эпифеноменальном вирусе](images/04-scientist.jpg)

<details>
<summary>Кадр 04 — Доклад об эпифеноменальном вирусе · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. Continue the exact same briefing room and four people from the attached image. Medium-wide shot: the same slender bespectacled grey-haired scientist in a white coat stands at the far end of the table, confidently presenting a completely blank evidence folder. The same heavyset silver-haired general listens intently; the sandy-haired thin-moustached colonel is worried, younger dark-haired clean-shaven captain raises a doubtful hand. The screen shows a normal unaltered brain scan with no writing. Dry absurdity: extraordinary certainty with zero evidence. Preserve face identities, costumes and room layout.</pre>

Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 028 **РАССКАЗЧИК** · [measured] /Спокойно представить следующего говорящего./

Оде́тый в лаборато́рный хала́т учёный встаёт в конце́ стола́.

> 029 **УЧЁНЫЙ** · [explaining] /Научный доклад с внешней уверенностью; финальный диагноз весомо./

Э́та боле́знь уничтожа́ет созна́ние без каки́х-ли́бо измене́ний в мо́зге. Мы попыта́лись разобра́ться в том, как передаётся заболева́ние. На́ше заключе́ние таково́: поско́льку боле́знь атаку́ет дуа́льные сво́йства обы́чной мате́рии, она́ должна́ де́йствовать вне на́шей вселе́нной. Мы име́ем де́ло с эпифеномена́льным ви́русом.

> 030 **ГЕНЕРАЛ ФРЕД** · [skeptical] /Коротко проверить надёжность вывода, с сомнением./

Вы уве́рены?

> 031 **УЧЁНЫЙ** · [confident] /Совершенно уверенный ответ; отсутствие доказательств учёного не смущает./

Наско́лько вообще́ мо́жно быть уве́ренным при по́лном отсу́тствии доказа́тельств.

> 032 **ГЕНЕРАЛ ФРЕД** · [commanding] /Жёстко раздать поручения; «Что, где, кто» короткими ударами./

Отли́чно. Подгото́вьте докла́д о ка́ждом когда́-ли́бо наблюда́вшемся эпифено́мене. Что, где, кто. Мне ну́жен спи́сок всего́, что не происходи́ло за после́дние пятьдеся́т лет.

> 033 **КАПИТАН МАД** · [hesitant] [questioning] /Осторожно возразить старшим; логический вопрос, не издёвка./

Е́сли ви́рус эпифеномена́льный, то отку́да мы зна́ем, что он существу́ет?

> 034 **УЧЁНЫЙ** · [confident] /Наставительно, словно объясняет очевидное./

Отту́да же, отку́да мы зна́ем о том, что у нас есть созна́ние.

> 035 **КАПИТАН МАД** · [hesitant] /Неуверенное согласие: принял ответ, но не вполне понял./

А, оке́й.

> 036 **ГЕНЕРАЛ ФРЕД** · [urgent] /Собранно потребовать результаты, тревога прорывается в темпе./

Как продвига́ются дела́ у на́ших враче́й в по́исках эпифеномена́льного лека́рства?

> 037 **УЧЁНЫЙ** · [disappointed] /Устало сообщить о неудаче; «Без толку» отдельно и тяжело./

Они́ перепро́бовали все изве́стные плаце́бо. Без то́лку. Что бы они́ ни де́лали — всё даёт како́й-ни́будь эффе́кт.

> 038 **ГЕНЕРАЛ ФРЕД** · [questioning] /Быстро предложить ещё один путь спасения./

Приглаша́ли гомеопа́тов?

> 039 **УЧЁНЫЙ** · [nervous] /Оправдывается перед начальством; «сэр» отчётливо, конец растеряннее./

Пыта́лся, сэр! Ни одного́ не нашёл!

> 040 **ГЕНЕРАЛ ФРЕД** · [matter-of-fact] /Серьёзно, без сарказма; затем предложить следующий вариант./

Чу́дненько. А дао́сы?

> 041 **УЧЁНЫЙ** · [resigned] /Сдержанно сообщить очередной тупик./

Они́ отка́зываются что-ли́бо де́лать.

> 042 **ГЕНЕРАЛ ФРЕД** · [hopeful] /Осторожное облегчение, будто наконец появился реальный шанс./

Тогда́ мы ещё мо́жем быть спасены́.

> 043 **ПОЛКОВНИК ТОДД** · [hesitant] [hopeful] /Неуверенно предложить спасительную кандидатуру./

Как насчёт Дэ́вида Ча́лмерса? Мо́жет, вы́звать его́?

> 044 **ГЕНЕРАЛ ФРЕД** · [somber] /После имени тяжёлая пауза; сообщает о потере./

Ча́лмерс... он был одно́й из пе́рвых жертв.

> 045 **ПОЛКОВНИК ТОДД** · [fearful] /Короткий сдавленный ужас, не громкий выкрик./

О, нет.

![Кадр 05 — Чалмерс за пуленепробиваемым стеклом](images/05-chalmers.jpg)

<details>
<summary>Кадр 05 — Чалмерс за пуленепробиваемым стеклом · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. First attached image is a real photographic facial reference for David Chalmers: preserve his recognizable face, hair and age. Second attachment is style reference only, do not bring military characters into this scene. Fictional satirical scene, not a documentary photograph. Chalmers, wearing a casual dark jacket and shirt, stands inside a large clear bulletproof-glass isolation enclosure in a concrete laboratory, insisting with open hands that he is perfectly fine; his expression mixes irritation and uncertainty. Outside the glass, a clean-shaven middle-aged doctor with dark hair, a white coat and blue shirt recoils in irrational horror; a short-haired woman nurse in pale blue scrubs looks resigned. Chalmers is healthy, alert and entirely human, no glowing eyes, no restraints, no blood. Eye-level medium-wide framing clearly showing the glass boundary and all three people.</pre>

Референс: `references/chalmers.jpg` — фотография Дэвида Чалмерса; источник: https://consc.net/ (оригинал: https://consc.net/djc1.jpg).
Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 046 **РАССКАЗЧИК** · [serious] /Перенести действие к камере; пуленепробиваемое стекло и беспокойное хождение./

Ка́мера со сте́нами из пуленепробива́емого стекла́. Внутри́ взад-вперёд хо́дит Дэ́вид Ча́лмерс.

> 047 **ДОКТОР** · [urgent] /Громко дозваться через стекло; настойчивость нарастает, без истерики./

Дэ́вид! Дэ́вид Ча́лмерс! Вы меня́ слы́шите?

> 048 **ЧАЛМЕРС** · [matter-of-fact] /Обычный ясный ответ здорового человека./

Да.

> 049 **МЕДСЕСТРА** · [resigned] /Устало и печально; она уже не ждёт результата./

Э́то бесполе́зно, до́ктор.

> 050 **ЧАЛМЕРС** · [insisting] /Начать уверенным самооправданием; на «Я знаю» появляется неуверенность, конец теряется./

Со мной всё в поря́дке. Я иссле́довал со́бственное созна́ние и не обнару́жил никаки́х измене́ний. {неуверенно; к концу теряет нить} Я зна́ю, что и́менно так я и до́лжен был бы отве́тить, но…

> 051 **РАССКАЗЧИК** · [tense] /Передать ужас доктора, не превращая рассказчика в кричащего участника./

До́ктор в у́жасе отвора́чивается от стекла́.

> 052 **ДОКТОР** · [panicking] /Голос дрожит и сбивается; он отшатывается, не может принять услышанное./

Его́ слова́… они́… они́ ничего́ не зна́чат.

> 053 **ЧАЛМЕРС** · [frustrated] /Возмущённо защищает свою позицию; ко второй фразе голос повышается./

Э́то како́е-то гроте́скное искаже́ние мои́х филосо́фских взгля́дов. Таки́е ве́щи не мо́гут происходи́ть в действи́тельности!

> 054 **ДОКТОР** · [questioning] /Простой искренний вопрос; краткое возвращение рассудочности./

Почему́ нет?

> 055 **МЕДСЕСТРА** · [questioning] /Подхватить вопрос с любопытством, не передразнивать./

Да, почему́ нет?

> 056 **ЧАЛМЕРС** · [hesitant] [uncertain] /Начать объяснение и растерянно замолчать: ответа нет./

Потому́ что...

![Кадр 06 — Деннетт прибывает к воротам](images/06-dennett-arrives.jpg)

<details>
<summary>Кадр 06 — Деннетт прибывает к воротам · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. First attached photo is the facial and body reference for Daniel Dennett: preserve his recognizable bald head, broad face, heavyset build and full white beard. Second attachment is overall illustrated style only. This is a fictional action-comedy parody, not an actual event. Wide low-angle shot on a dirty access road beside immense steel gates of a giant brutalist concrete complex, low hills behind. Dennett has just stopped a WHITE motorcycle, black sunglasses, a black LEATHER suit with a BLACK LEATHER NECKTIE, shiny SILVER METALLIC BOOTS, white beard lifted by the wind. Two different guards in dark navy police uniforms approach him: one older square-faced dark-haired guard, one younger slim fair-haired guard. Include small blank badge patches, no text. His posture is relaxed and self-assured, guards stern and suspicious. Clearly show the white motorcycle and silver boots.</pre>

Референс: `references/dennett.jpg` — фотография Дэниела Деннетта; источник: https://now.tufts.edu/2024/05/14/sign-great-mentor-appreciation-daniel-dennett (оригинал: https://now.tufts.edu/sites/default/files/uploaded-assets/images/2024-05/240514_dennett_appreciation_lg.jpg; фото: Alonso Nichols (credited by Tufts Now).).
Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 057 **РАССКАЗЧИК** · [measured] /Новая сцена; описать тяжёлые ворота и полицейских./

Сце́на меня́ется. Два офице́ра поли́ции охраня́ют гря́зный прое́зд к внуши́тельным стальны́м воро́там гига́нтского бето́нного ко́мплекса. На их унифо́рме — бе́йджи «Управле́ние по надзо́ру за психофизи́ческими зако́нами».

> 058 **ПЕРВЫЙ ОФИЦЕР** · [stern] /Наставление старшего; перечислять убеждённо, финальное отрицание жёстко./

С э́тими хи́трыми ублю́дками на́до держа́ть у́хо востро́. Они́ вы́глядят как лю́ди. Они́ мо́гут разгова́ривать как лю́ди. Они́ иденти́чны лю́дям на атома́рном у́ровне. Но они́ не лю́ди.

> 059 **ВТОРОЙ ОФИЦЕР** · [disdainful] /Презрение сквозь зубы./

Гря́зные вы́родки.

> 060 **РАССКАЗЧИК** · [storytelling] /Чуть оживить темп эффектного появления; не изображать голосом двигатель./

Над холма́ми раздаётся рёв дви́гателя. На бе́лом мотоци́кле е́дет мужчи́на: чёрные солнцезащи́тные очки́, чёрный ко́жаный костю́м с чёрным ко́жаным га́лстуком и сере́бряные металли́ческие боти́нки. Его́ бе́лая борода́ развева́ется на ветру́. Он тормози́т пе́ред воро́тами. Офице́ры бегу́т к мотоци́клу.

> 061 **ПЕРВЫЙ ОФИЦЕР** · [stern] /Официальное требование остановившемуся незнакомцу./

Назови́те причи́ны своего́ визи́та.

> 062 **ДЕННЕТТ** · [calm] /Спокойный прямой вопрос человека, владеющего ситуацией./

Вы де́ржите Дэ́вида Ча́лмерса здесь?

> 063 **ВТОРОЙ ОФИЦЕР** · [suspicious] /Грубо и насторожённо; второй вопрос с нажимом./

Тебе́-то како́е де́ло? Ты его́ друг?

> 064 **ДЕННЕТТ** · [confident] /Сухое уточнение, затем твёрдое утверждение о правах./

Я бы не сказа́л. Но да́же у зо́мби есть права́.

> 065 **ПЕРВЫЙ ОФИЦЕР** · [commanding] /Снисходительное требование, пока ещё уверен в своей власти./

Хорошо́, па́рень, покажи́-ка свои́ ква́лиа.

> 066 **ДЕННЕТТ** · [matter-of-fact] /Без смущения и без вызова: простой факт./

У меня́ их нет.

> 067 **РАССКАЗЧИК** · [tense] /Коротко и быстро обозначить резкое движение./

Второ́й офице́р ре́зко выта́скивает пистоле́т и наставля́ет его́ на мужчи́ну.

> 068 **ВТОРОЙ ОФИЦЕР** · [alarmed] /Резкий тревожный выкрик: обнаружил угрозу; не победный смех./

Ага́! Зо́мби!

> 069 **ПЕРВЫЙ ОФИЦЕР** · [correcting] /Уверенно одёрнуть напарника, объясняя правило./

Не. Зо́мби утвержда́ют, что у них ква́лиа есть.

> 070 **ВТОРОЙ ОФИЦЕР** · [uncertain] /Смущённый вопрос: пытается восстановить понятную картину./

Так что, он просто́й челове́к?

> 071 **ПЕРВЫЙ ОФИЦЕР** · [hesitant] /Уже сам замечает противоречие; уверенность ослабевает к концу./

Не. Они́ утвержда́ют то же са́мое.

> 072 **РАССКАЗЧИК** · [quietly] /Замедлить действие, оставить неловкую паузу./

Офице́ры смо́трят на мужчи́ну, кото́рый мо́лча ждёт.

> 073 **ВТОРОЙ ОФИЦЕР** · [hesitant] /Зависшее растерянное междометие; не комический стон./

Эмм...

> 074 **ПЕРВЫЙ ОФИЦЕР** · [uneasy] /Насторожённо, уже без прежней командной уверенности./

Ты кто?

> 075 **ДЕННЕТТ** · [confident] /Низко, твёрдо и нагло; не выкрикивать и не хихикать./

Я Дэ́ниел Де́ннетт, су́ки.

![Кадр 07 — Я един с моим телом](images/07-dennett-action.jpg)

<details>
<summary>Кадр 07 — Я един с моим телом · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. First photo anchors the real facial likeness of Daniel Dennett; second illustration anchors his exact fictional black leather suit and tie, silver boots, white motorcycle, the two guards and steel-gated concrete complex. New dynamic medium-wide action shot in that same location: the heavyset white-bearded Dennett in sunglasses has just used a sword to slice the younger fair-haired guard's pistol in two; broken metal gun pieces fall with small sparks, the guard recoils in disbelief. The older dark-haired guard stumbles away in the background. Dennett is calm, physically grounded, sword held with anatomically plausible hands. No bodily cutting, no injuries, no blood, no gore, no supernatural effects. Single frozen cinematic moment, not sequential panels. Preserve recognizable face, stocky body and black leather necktie, rather than replacing him with a young action hero.</pre>

Референс: `references/dennett.jpg` — фотография Дэниела Деннетта; источник: https://now.tufts.edu/2024/05/14/sign-great-mentor-appreciation-daniel-dennett (оригинал: https://now.tufts.edu/sites/default/files/uploaded-assets/images/2024-05/240514_dennett_appreciation_lg.jpg; фото: Alonso Nichols (credited by Tufts Now).).
Референс: `06-dennett-arrives/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 076 **РАССКАЗЧИК** · [animated] /Быстро, но разборчиво описать удары; на отступлении темп слегка отпустить./

Как бу́дто из ниотку́да Де́ннетт выта́скивает меч и рассека́ет пистоле́т второ́го офице́ра. Пе́рвый офице́р тя́нется за свои́м пистоле́том, но Де́ннетт уже́ стои́т за его́ спино́й и ре́зко бьёт его́ по ше́е. Пе́рвый офице́р па́дает на зе́млю. Второ́й испу́ганно отступа́ет.

> 077 **ВТОРОЙ ОФИЦЕР** · [panicking] /Испуганный срыв на первом восклицании; вопрос торопливый, почти захлёбывается./

Э́то невозмо́жно! Как ты сде́лал э́то?

> 078 **ДЕННЕТТ** · [calm] [confident] /Без усилия, будто объясняет элементарное./

Я еди́н с мои́м те́лом.

> 079 **РАССКАЗЧИК** · [serious] /После быстрого удара замедлить взгляд на комплекс и сжатие меча./

Де́ннетт роня́ет второ́го офице́ра ещё одни́м уда́ром и направля́ется к воро́там. Он смо́трит на гига́нтский бето́нный ко́мплекс и кре́пко сжима́ет свой меч.

> 080 **ДЕННЕТТ** · [quietly] /Тихо, самому себе; без иронии./

Ло́жка существу́ет.

![Кадр 08 — Письмо: заражены мы](images/08-letter.jpg)

<details>
<summary>Кадр 08 — Письмо: заражены мы · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. Return to the exact four characters and concrete briefing room in the reference image, same faces, uniforms and seating relationships. The heavyset silver-haired general Fred has opened a sealed envelope and holds one sheet of paper, seen from its blank reverse, stunned into silence. The lean sandy-haired thin-moustached colonel Todd stares in dawning horror; the younger dark-haired captain Mad leans forward anxiously; grey-haired scientist quiet in the background. Envelope torn open on the dark table, neglected coffee, a normal peaceful city on the wall screen. Their world is collapsing only in their minds, no actual destruction. Tight ensemble framing, oppressive stillness, paper and faces are focal points.</pre>

Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 081 **РАССКАЗЧИК** · [serious] /Резкий возврат в тревожный штаб./

Сце́на меня́ется. Сно́ва генера́л Фред и остальны́е вое́нные.

> 082 **ГЕНЕРАЛ ФРЕД** · [grave] /Сдерживает потрясение, военный доклад превращается в сообщение о катастрофе./

Я то́лько что получи́л све́жую сво́дку. Мы потеря́ли Детро́йт.

> 083 **КАПИТАН МАД** · [hesitant] /Неловко начинает неуместную шутку, сам осекается на «но»./

Не хо́чется говори́ть «ска́тертью доро́га», но…

> 084 **ГЕНЕРАЛ ФРЕД** · [shaken] /Пауза после названия страны; дальше говорит с трудом, почти не веря./

Австра́лию... редуци́ровали до а́томов.

> 085 **ПОЛКОВНИК ТОДД** · [worried] /Тревога нарастает; со «Всей человеческой цивилизации» переходит в панику, финал отчаянный./

Эпифеномена́льный ви́рус распространя́ется всё быстре́е. {паника нарастает; ускоряется, почти срывается} Всей челове́ческой цивилиза́ции грози́т растворе́ние в абсолю́тной норма́льности. Возмо́жно, мы наблюда́ем… середи́ну исто́рии челове́чества.

> 086 **КАПИТАН МАД** · [hesitant] [worried] /Робкая попытка найти выход, голос менее уверенный, чем раньше./

С зо́мби мо́жно вести́ перегово́ры?

> 087 **ГЕНЕРАЛ ФРЕД** · [strained] /Держит командный тон из последних сил; ответ кажется дурным знаком./

Мы отпра́вили им не́сколько сообще́ний. И получи́ли оди́н отве́т.

> 088 **КАПИТАН МАД** · [anxious] /Нетерпеливо, с опаской ждёт содержания ответа./

Что там?

> 089 **ГЕНЕРАЛ ФРЕД** · [serious] /Коротко, собранно; скрывает собственный страх./

Сейча́с уви́дим.

> 090 **РАССКАЗЧИК** · [tense] /Замедлить вскрытие письма; последняя фраза тихо, дать паузу./

Ордина́рец передаёт в ру́ки генера́ла запеча́танный конве́рт. Генера́л вскрыва́ет конве́рт, выта́скивает лист бума́ги и чита́ет. В ко́мнате воцаря́ется тишина́.

> 091 **КАПИТАН МАД** · [nervous] /Нарушает затянувшуюся тишину, тревожнее предыдущего вопроса./

Что они́ говоря́т?

> 092 **ГЕНЕРАЛ ФРЕД** · [shaken] [hesitant] /Трудно произнести смысл письма; выделить «мы», не кричать./

Они́ говоря́т... что э́то мы поражены́ э́тим ви́русом.

![Кадр 09 — Я ничего не чувствую](images/09-tear.jpg)

<details>
<summary>Кадр 09 — Я ничего не чувствую · промпт иллюстрации</summary>

**Не озвучивать.** Точный промпт для генерации изображения:

<pre>Cinematic satirical philosophical thriller illustration, landscape 16:9, realistic painted graphic-novel finish, cool teal shadows and warm practical lamps, subtle film grain, restrained serious acting. Single coherent full-frame composition, no collage, no captions, no lettering, no watermarks. All people look alive and ordinary: philosophical zombies are physically indistinguishable from normal humans. No gore, no undead makeup, no supernatural glow. Final intimate close-up of the SAME lean colonel Todd from the briefing reference: sandy short hair, thin moustache, olive uniform. He raises his hands toward his eyes in panic turning to grief; one clear tear runs down his cheek. Human skin, weary eyes, entirely normal living person, not a robot. General Fred and captain Mad softly out of focus behind him in the same concrete room; muted screen light. Emotional contradiction: an obviously emotional man believes he feels nothing. Sincere sorrow, not exaggerated caricature, no text. Keep this colonel distinctly different from the heavyset silver-haired general.</pre>

Референс: `02-briefing/image-1.png` — ранее созданная иллюстрация сцены (визуальный стиль/персонажи согласно промпту).

</details>

> 093 **РАССКАЗЧИК** · [quietly] /Тяжёлая тишина, медленное движение рук к глазам./

В ко́мнате воцаря́ется гробово́е молча́ние. Полко́вник Тодд поднима́ет ру́ки к глаза́м.

> 094 **ПОЛКОВНИК ТОДД** · [panicking] /Настоящая паника осознания; второй повтор торопливее, «Я...» обрывается./

Бо́же мой, э́то пра́вда. Э́то пра́вда. Я...

> 095 **РАССКАЗЧИК** · [softly] /Тихо и бережно, без мелодраматического нажима./

Слеза́ ска́тывается по щеке́ полко́вника То́дда.

> 096 **ПОЛКОВНИК ТОДД** · [whispers] [devastated] /После паники — опустошение и горе; едва слышно, не роботизированно./

Я ничего́ не чу́вствую.

> 097 **РАССКАЗЧИК** · [measured] /Сухо и спокойно; короткие паузы между тремя предложениями./

Экра́н черне́ет. Звук исчеза́ет. Фильм продолжа́ется в то́чности как пре́жде.

## Примечание к переводу (не озвучивать)

В №057 оригинальное `BRIDGING LAW ENFORCEMENT AGENCY` соединяет психофизические «связующие законы» (*bridging laws*) с правоохранительным ведомством (*law enforcement agency*). «Управление по надзору за психофизическими законами» передаёт эту игру слов не буквально.

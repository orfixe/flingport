// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: Russian for Optimise TV (TVTweaksWindow.swift); the same wording as desktop
/// fling_tvtweaks.py (its English is fling_app.py's table).
enum TVTweaksRU {
    static let exact: [String: String] = [
        "Optimise…": "Оптимизация…",
        "Optimise TV": "Оптимизация ТВ",
        "FlingPort — optimise TV": "FlingPort — оптимизация ТВ",
        "Warning": "Внимание",
        TweakWords.disclaimer: "Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций.",
        TweakWords.warning: "FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё».",
        TweakWords.onlyDisables: "FlingPort только отключает приложения (pm disable-user): ничего не удаляет и не стирает данные. Отключается только то, что вы выберете.",
        TweakWords.fireOS: "Это Fire OS (Amazon), а не Google TV. Часть служб Amazon защищена и не отключится, а обновление Fire OS может включить отключённое обратно.",
        "Check": "Проверить",
        "Restore all": "Вернуть всё",
        "Disable selected": "Отключить выбранное",
        "Yes, disable": "Да, отключить",
        "Show": "Показать",
        "Safe": "Безопасно",
        "Caution": "Осторожно",
        "Expert": "Для опытных",
        "Ads, promos, telemetry and demo modes: what you use keeps working.":
            "Реклама, промо, телеметрия и демо-режимы: то, чем вы пользуетесь, продолжит работать.",
        "Some feature goes away — the description says which.": "Какая функция пропадёт, сказано в описании.",
        "System parts some TVs rely on. Only if you know what you are doing.":
            "Системные части, на которые опираются некоторые ТВ. Только если понимаете, что делаете.",
        "disabled by FlingPort": "отключено FlingPort",
        "already off": "уже отключено",
        "disabled on {n} TVs": "отключают на {n} ТВ",
        "Select all": "Все",
        "Disable again": "Отключить снова",
        "The TV turned back on: {names}": "ТВ включил обратно: {names}",
        TVTweaks.forInputs: "нужно для входов HDMI",
        TVTweaks.turnedBack: "ТВ сразу включил обратно",
        TVTweaks.noAnswer: "ТВ не ответил. Попробуйте ещё раз.",
        "changed by FlingPort": "изменено FlingPort",
        "already 0.5": "уже 0,5",
        "Faster animations (×0.5)": "Анимации быстрее (×0,5)",
        "Window, transition and UI animations take half as long. Now: ":
            "Окна, переходы и анимации интерфейса в два раза короче. Сейчас: ",
        ". FlingPort keeps the old values and puts them back with “Restore all”.":
            ". Прежние значения FlingPort запомнит и вернёт кнопкой «Вернуть всё».",
        "windows": "окна",
        "transitions": "переходы",
        "animator": "анимации",
        "No TV chosen — choose one in FlingPort's panel.": "Телевизор не выбран — выберите его в панели FlingPort.",
        "ADB to this TV isn't connected. Connect it in the panel's ADB block, then press “Check”.":
            "ADB к этому ТВ не подключён. Подключите его в блоке ADB в панели и нажмите «Проверить».",
        "Looking at what's installed on the TV…": "Смотрю, что установлено на ТВ…",
        "The TV didn't answer: ": "ТВ не ответил: ",
        "Unknown TV": "Неизвестный ТВ",
        "Profiles: ": "Профили: ",
        "After a firmware update the TV may turn apps back on — disable them again.":
            "После обновления прошивки ТВ может включить приложения обратно — отключите их снова.",
        "Found on the TV: {n}, still on: {on}. Nothing is ticked — choose what to disable.":
            "Найдено на ТВ: {n}, из них включено: {on}. Ничего не отмечено — выберите сами.",
        "This TV has none of the apps on FlingPort's lists — nothing to clean up.":
            "На этом ТВ нет приложений из списков FlingPort — чистить нечего.",
        "Faster interface": "Ускорение интерфейса",
        "Another TV is chosen — press “Check”.": "Выбран другой телевизор — нажмите «Проверить».",
        "Nothing selected.": "Ничего не выбрано.",
        "…and {n} more": "…и ещё {n}",
        "Disable on “{tv}”: {n}?": "Отключить на «{tv}»: {n}?",
        "waiting…": "ждёт…",
        "Disabling {i} of {n}: {pkg}…": "Отключаю {i} из {n}: {pkg}…",
        "✓ disabled": "✓ отключено",
        "✓ enabled": "✓ включено",
        "✗ failed": "✗ не вышло",
        "Disabled: {ok} of {n}.": "Отключено: {ok} из {n}.",
        "Animations: 0.5.": "Анимации: 0,5.",
        "Animations: failed.": "Анимации: не вышло.",
        "Animations: as before.": "Анимации: как было.",
        "If something misbehaves, press “Restore all”.": "Если что-то работает не так — нажмите «Вернуть всё».",
        "Not everything worked — see below.": "Выполнено не всё — подробности ниже.",
        "Done.": "Готово.",
        "Failed:": "Не вышло:",
        "FlingPort hasn't changed anything on this TV.": "FlingPort ничего не менял на этом ТВ.",
        "Turn back on everything FlingPort changed on “{tv}” ({n})?":
            "Включить обратно всё, что FlingPort изменил на «{tv}» ({n})?",
        "Enabling {i} of {n}: {pkg}…": "Включаю {i} из {n}: {pkg}…",
        "Turned back on: {ok} of {n}.": "Включено обратно: {ok} из {n}.",
        "tv-cleanup.json is missing from this FlingPort": "В этой сборке FlingPort нет tv-cleanup.json",
    ]
}

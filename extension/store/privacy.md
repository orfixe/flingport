# FlingPort browser extension — privacy

*Last updated: 23 December 2026*

The FlingPort extension has no servers, accounts, analytics, ads or trackers. It talks only to
the FlingPort desktop app on **your own computer** (`http://127.0.0.1`, ports 47613–47622).

## What goes to the FlingPort app on your computer

- The address and title of the active tab, when you switch tabs or once a minute while the browser
  is in front — so the app's "Cast this tab" knows the page. You can turn this off in the
  extension's options ("Let FlingPort see which tab is open"). Tabs in private windows are never sent.
- When you cast: the page's address, the position of its video player, and on YouTube the audio
  track and the captions language that are on — so the TV plays it the same way.
- The same for what you add to the queue. The queue and the list of recent casts are kept by the
  FlingPort app on your computer, and the popup shows them. Casts from private windows are marked,
  so the app doesn't keep them (FlingPort for Windows and Linux; an older app doesn't know the mark).
- Before anything is sent, the program on that port must answer that it is FlingPort.

The FlingPort app then sends the link to your TV (or to yt-dlp on your computer to find the
video's stream), as you asked.

## What stays in your browser

- Your options. With an older FlingPort app also up to 8 recent casts (address, title, time).
  Turn off "Remember recent casts" and casts from this browser are not remembered, here or in the
  app; "Clear" empties both lists. Nothing from private windows is kept in the browser.

## What is never done

- No data is sent to the developer or any third party, sold, or used for advertising.
- Pages are read only when you cast or open the popup (or, with the optional YouTube access you turn on, on YouTube
  video pages); the extension never reads forms, passwords or cookies.

## Contact

Questions: https://github.com/orfixe/flingport/issues — security issues: see SECURITY.md in the
repository.

---

# Расширение FlingPort — конфиденциальность

*Обновлено: 23 декабря 2026 г.*

У расширения FlingPort нет серверов, учётных записей, аналитики, рекламы и трекеров. Оно общается
только с приложением FlingPort **на вашем компьютере** (`http://127.0.0.1`, порты 47613–47622).

## Что уходит в приложение FlingPort на вашем компьютере

- Адрес и заголовок активной вкладки — при переключении вкладок и раз в минуту, пока браузер на
  переднем плане, чтобы отправка вкладки из самого приложения знала страницу. Это можно
  выключить в настройках расширения («Показывать FlingPort, какая вкладка открыта»). Вкладки приватных окон не передаются никогда.
- При отправке на ТВ: адрес страницы, позиция её видеоплеера, а на YouTube — включённые звуковая
  дорожка и язык субтитров, чтобы телевизор показал так же.
- То же для добавленного в очередь. Очередь и список недавних отправок хранит приложение FlingPort на
  вашем компьютере, окошко расширения их показывает. Отправки из приватных окон помечаются, и
  приложение их не сохраняет (FlingPort для Windows и Linux; старое приложение этой пометки не знает).
- Прежде чем что-либо отправить, программа на этом порту должна ответить, что она — FlingPort.

Дальше приложение FlingPort отправляет ссылку на ваш телевизор (или в yt-dlp на вашем компьютере,
чтобы найти поток видео) — как вы и попросили.

## Что остаётся в браузере

- Настройки. Со старым приложением FlingPort — ещё до 8 недавних отправок (адрес, заголовок, время).
  Выключите «Запоминать недавние отправки», и отправки из этого браузера не запомнятся ни здесь, ни в
  приложении; «Очистить» очищает оба списка. Из приватных окон в браузере ничего не сохраняется.

## Чего не происходит никогда

- Данные не передаются разработчику или третьим лицам, не продаются и не используются для рекламы.
- Страницы читаются только при отправке и пока открыто окошко расширения (или, с включённым вами доступом к YouTube, на страницах
  видео YouTube); расширение никогда не читает формы, пароли и cookie.

## Связь

Вопросы: https://github.com/orfixe/flingport/issues — уязвимости: см. SECURITY.md в репозитории.

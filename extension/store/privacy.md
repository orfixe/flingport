# FlingPort browser extension — privacy

*Last updated: 23 December 2026*

The FlingPort extension has no servers, accounts, analytics, ads or trackers. It talks only to
the FlingPort desktop app on **your own computer** (`http://127.0.0.1`, ports 47613–47622).
One thing comes from the internet: while something plays on the TV, the popup shows its cover,
which the browser loads from the address the TV or FlingPort gives (for YouTube, Google's picture server).

## What goes to the FlingPort app on your computer

- The address and title of the active tab, when you switch tabs or once a minute while the browser
  is in front — so the app's "Cast this tab" knows the page. With them goes the browser's name and, on
  a page the extension may read at that moment (see below), what its video player says: position, length,
  the video file's address and, on YouTube, the audio track and captions language. You can turn all this off in the
  extension's options ("Let FlingPort see which tab is open"). Tabs in private windows are never sent this way.
- When you cast, also from a private window: the address and title of the page, link or video, the position of
  the video player, the video file's address, and on YouTube the audio track and the captions language that
  are on — so the TV plays it the same way.
- The text you selected, when you choose "Type … on the TV" in the right-click menu.
- The same for what you add to the queue. The queue and the list of recent casts are kept by the
  FlingPort app on your computer, and the popup shows them. Casts from private windows are marked,
  so the app doesn't keep them. This is so with FlingPort for Windows and Linux; an older app doesn't know
  the mark, and the Mac app has no queue and no such list.
- Before anything is sent, the program on that port must answer that it is FlingPort.

The FlingPort app then sends the link to your TV (or to yt-dlp on your computer to find the
video's stream), as you asked.

## What stays in your browser

- Your options. With an older FlingPort app or the Mac one also up to 8 recent casts (address, title, time).
  Turn off "Remember recent casts" and casts from this browser are not remembered, here or in the
  app; "Clear" empties both lists. Nothing from private windows is kept in the browser.

## What is never done

- No data is sent to the developer or any third party, sold, or used for advertising.
- Pages are not read without you: a page's video player is read once you press the extension's button, menu
  item or shortcut there, and until you leave that page. With the optional YouTube access you turn on, it is also read on
  YouTube's pages without a press. The extension never reads forms, passwords or cookies.

## Contact

Questions: https://github.com/orfixe/flingport/issues — security issues: see SECURITY.md in the
repository.

---

# Расширение FlingPort — конфиденциальность

*Обновлено: 23 декабря 2026 г.*

У расширения FlingPort нет серверов, учётных записей, аналитики, рекламы и трекеров. Оно общается
только с приложением FlingPort **на вашем компьютере** (`http://127.0.0.1`, порты 47613–47622).
Из интернета приходит одно: пока на ТВ что-то играет, окошко расширения показывает обложку, и браузер загружает
её с адреса, который дал телевизор или FlingPort (для YouTube — с сервера картинок Google).

## Что уходит в приложение FlingPort на вашем компьютере

- Адрес и заголовок активной вкладки — при переключении вкладок и раз в минуту, пока браузер на
  переднем плане, чтобы отправка вкладки из самого приложения знала страницу. Вместе с ними уходит название
  браузера, а со страницы, которую расширению сейчас можно читать (см. ниже), — данные её видеоплеера: позиция,
  длительность, адрес видеофайла, а на YouTube ещё звуковая дорожка и язык субтитров. Всё это можно
  выключить в настройках расширения («Показывать FlingPort, какая вкладка открыта»). Вкладки приватных окон так не передаются никогда.
- При отправке на ТВ, в том числе из приватного окна: адрес и заголовок страницы, ссылки или видео, позиция
  видеоплеера, адрес видеофайла, а на YouTube — включённые звуковая дорожка и язык субтитров, чтобы
  телевизор показал так же.
- Выделенный текст, когда вы выбираете в меню правой кнопки «Напечатать … на ТВ».
- То же для добавленного в очередь. Очередь и список недавних отправок хранит приложение FlingPort на
  вашем компьютере, окошко расширения их показывает. Отправки из приватных окон помечаются, и
  приложение их не сохраняет. Так в FlingPort для Windows и Linux; старое приложение этой пометки не
  знает, а в приложении для Mac нет ни очереди, ни такого списка.
- Прежде чем что-либо отправить, программа на этом порту должна ответить, что она — FlingPort.

Дальше приложение FlingPort отправляет ссылку на ваш телевизор (или в yt-dlp на вашем компьютере,
чтобы найти поток видео) — как вы и попросили.

## Что остаётся в браузере

- Настройки. Со старым приложением FlingPort или приложением для Mac — ещё до 8 недавних отправок (адрес, заголовок, время).
  Выключите «Запоминать недавние отправки», и отправки из этого браузера не запомнятся ни здесь, ни в
  приложении; «Очистить» очищает оба списка. Из приватных окон в браузере ничего не сохраняется.

## Чего не происходит никогда

- Данные не передаются разработчику или третьим лицам, не продаются и не используются для рекламы.
- Страницы не читаются без вас: видеоплеер страницы читается после того, как вы нажали на ней кнопку расширения, пункт
  его меню или сочетание клавиш, и пока вы с неё не ушли. С включённым вами доступом к YouTube он читается на
  страницах YouTube и без нажатия. Формы, пароли и cookie расширение не читает никогда.

## Связь

Вопросы: https://github.com/orfixe/flingport/issues — уязвимости: см. SECURITY.md в репозитории.

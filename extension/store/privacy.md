# FlingPort browser extension — privacy

*Last updated: 21 December 2026*

The FlingPort extension has no servers, accounts, analytics, ads or trackers. It talks only to
the FlingPort desktop app on **your own computer** (`http://127.0.0.1`, ports 47613–47622).

## What goes to the FlingPort app on your computer

- The address and title of the active tab, when you switch tabs or once a minute while the browser
  is in front — so the app's "Cast this tab" knows the page. You can turn this off in the
  extension's options ("Let FlingPort see which tab is open"). Tabs in private windows are never sent.
- When you cast: the page's address, the position of its video player, and on YouTube the audio
  track and the captions language that are on — so the TV plays it the same way.
- Before anything is sent, the program on that port must answer that it is FlingPort.

The FlingPort app then sends the link to your TV (or to yt-dlp on your computer to find the
video's stream), as you asked.

## What stays in your browser

- Your options and up to 8 recent casts (address, title, time) in the browser's extension
  storage. Turn off "Remember recent casts" or press "Clear" to delete them. Nothing from private
  windows is kept.

## What is never done

- No data is sent to the developer or any third party, sold, or used for advertising.
- Pages are read only when you cast (or, with the optional YouTube access you turn on, on YouTube
  video pages); the extension never reads forms, passwords or cookies.

## Contact

Questions: https://github.com/orfixe/flingport/issues — security issues: see SECURITY.md in the
repository.

---

# Расширение FlingPort — конфиденциальность

*Обновлено: 21 декабря 2026 г.*

У расширения FlingPort нет серверов, учётных записей, аналитики, рекламы и трекеров. Оно общается
только с приложением FlingPort **на вашем компьютере** (`http://127.0.0.1`, порты 47613–47622).

## Что уходит в приложение FlingPort на вашем компьютере

- Адрес и заголовок активной вкладки — при переключении вкладок и раз в минуту, пока браузер на
  переднем плане, чтобы отправка вкладки из самого приложения знала страницу. Это можно
  выключить в настройках расширения («Показывать FlingPort, какая вкладка открыта»). Вкладки приватных окон не передаются никогда.
- При отправке на ТВ: адрес страницы, позиция её видеоплеера, а на YouTube — включённые звуковая
  дорожка и язык субтитров, чтобы телевизор показал так же.
- Прежде чем что-либо отправить, программа на этом порту должна ответить, что она — FlingPort.

Дальше приложение FlingPort отправляет ссылку на ваш телевизор (или в yt-dlp на вашем компьютере,
чтобы найти поток видео) — как вы и попросили.

## Что остаётся в браузере

- Настройки и до 8 недавних отправок (адрес, заголовок, время) в хранилище расширения. Выключите
  «Запоминать недавние отправки» или нажмите «Очистить», чтобы их удалить. Из приватных окон
  ничего не сохраняется.

## Чего не происходит никогда

- Данные не передаются разработчику или третьим лицам, не продаются и не используются для рекламы.
- Страницы читаются только при отправке (или, с включённым вами доступом к YouTube, на страницах
  видео YouTube); расширение никогда не читает формы, пароли и cookie.

## Связь

Вопросы: https://github.com/orfixe/flingport/issues — уязвимости: см. SECURITY.md в репозитории.

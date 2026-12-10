-- SPDX-License-Identifier: MIT
-- Copyright (c) 2026 orfixe and the Fling port contributors
-- "Flingport Installer.app": install, update or remove Flingport without Terminal.
-- All the work is done by install.sh / uninstall.sh in this app's Resources (the same
-- macos/install.sh as the Terminal install): the release must match the signed
-- SHA256SUMS.txt, and the Flingport already there stays if anything fails.
-- Built by macos/build-installer.sh.

property ru : false
property logFile : ""

on T(en, rus)
	if ru then return rus
	return en
end T

on run
	set ru to (user locale of (system info)) starts with "ru"
	set home to POSIX path of (path to home folder)
	-- tests: a separate home folder, so the Flingport of this Mac is not touched
	set testHome to system attribute "FLING_PORT_HOME"
	if testHome is not "" then set home to testHome & "/"
	set logFile to home & "Library/Logs/Flingport Installer.log"
	set appPath to system attribute "FLING_PORT_APP"
	if appPath is "" then set appPath to home & "Applications/Flingport.app"
	set shown to my tilde(appPath, home)

	set ver to ""
	try
		set ver to do shell script "test -d " & quoted form of appPath & " && /usr/bin/plutil -extract CFBundleShortVersionString raw -o - " & quoted form of (appPath & "/Contents/Info.plist")
	end try

	if ver is "" then
		set r to display dialog T("Install Flingport into " & shown & "?" & return & return & ¬
			"Downloads the latest release from github.com/orfixe/flingport, checks it against the signed SHA256SUMS.txt and starts Flingport.", ¬
			"Установить Flingport в " & shown & "?" & return & return & ¬
			"Скачает последний релиз с github.com/orfixe/flingport, сверит с подписанным SHA256SUMS.txt и запустит Flingport.") ¬
			with title "Flingport" buttons {T("Cancel", "Отмена"), T("Install", "Установить")} ¬
			default button 2 cancel button 1 with icon note
		my runScript("install.sh", appPath, T("Installing Flingport", "Установка Flingport"))
	else
		set r to display dialog T("Flingport " & ver & " is installed: " & shown & "." & return & return & ¬
			"Update: installs the latest signed release over it, settings stay." & return & ¬
			"Uninstall: removes Flingport and its data from this Mac.", ¬
			"Flingport " & ver & " установлен: " & shown & "." & return & return & ¬
			"Обновить: поставит последний подписанный релиз, настройки сохранятся." & return & ¬
			"Удалить: уберёт Flingport и его данные с этого Мака.") ¬
			with title "Flingport" buttons {T("Uninstall…", "Удалить…"), T("Cancel", "Отмена"), T("Update", "Обновить")} ¬
			default button 3 cancel button 2 with icon note
		if button returned of r is T("Update", "Обновить") then
			my runScript("install.sh", appPath, T("Updating Flingport", "Обновление Flingport"))
		else
			my confirmUninstall(appPath, shown)
		end if
	end if
end run

on confirmUninstall(appPath, shown)
	display dialog T("Remove Flingport?" & return & return & ¬
		"Removed: " & shown & ", ~/Library/Application Support/Fling Port and …/Fling (settings, TV keys), its logs and caches, its Keychain items (Kodi logins, Climate token)." & return & ¬
		"Kept: ~/Pictures/Fling, ~/.android/adbkey, catt and uv." & return & ¬
		"The TVs will ask to allow this Mac again after a new install.", ¬
		"Удалить Flingport?" & return & return & ¬
		"Удаляется: " & shown & ", ~/Library/Application Support/Fling Port и …/Fling (настройки, ключи ТВ), логи и кэш, его записи в Связке ключей (логины Kodi, токен Climate)." & return & ¬
		"Остаётся: ~/Pictures/Fling, ~/.android/adbkey, catt и uv." & return & ¬
		"После новой установки телевизоры снова спросят разрешение для этого Мака.") ¬
		with title "Flingport" buttons {T("Cancel", "Отмена"), T("Uninstall", "Удалить")} ¬
		default button 1 cancel button 1 with icon caution
	my runScript("uninstall.sh", appPath, T("Removing Flingport", "Удаление Flingport"))
end confirmUninstall

-- Runs a script from Resources in the background, shows its "==>" steps, reports the end.
on runScript(scriptName, appPath, title)
	set res to POSIX path of (path to me) & "Contents/Resources/"
	do shell script "mkdir -p " & quoted form of (do shell script "dirname " & quoted form of logFile)
	set rcFile to do shell script "/usr/bin/mktemp -t flingport-installer"
	-- minisign from Homebrew if it is there; never installed with it from here (FLING_PORT_NO_BREW)
	set envs to "PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin FLING_PORT_NO_BREW=1 FLING_PORT_APP=" & quoted form of appPath
	set testHome to system attribute "FLING_PORT_HOME"
	if testHome is not "" then set envs to envs & " HOME=" & quoted form of testHome
	repeat with v in {"FLING_PORT_FROM_DIR", "FLING_PORT_NO_LAUNCH", "FLING_PORT_TAG", "FLING_PORT_HOME"}
		set x to system attribute (v as text)
		if x is not "" then set envs to envs & " " & v & "=" & quoted form of x
	end repeat
	set cmd to "/usr/bin/env " & envs & " /bin/bash " & quoted form of (res & scriptName)
	-- the script's own output, kept in ~/Library/Logs for a report; rc file gets the exit code
	set pid to do shell script "( { echo \"== $(date) " & scriptName & "\"; " & cmd & "; } >> " & quoted form of logFile & ¬
		" 2>&1; echo $? > " & quoted form of rcFile & " ) > /dev/null 2>&1 < /dev/null & echo $!"
	set progress total steps to -1
	set progress description to title
	set progress additional description to ""
	set rc to ""
	try
		repeat
			delay 0.4
			set rc to do shell script "cat " & quoted form of rcFile
			if rc is not "" then exit repeat
			set stepLine to do shell script "grep '^==> ' " & quoted form of logFile & " | tail -1 | cut -c5-"
			set progress additional description to stepLine
		end repeat
	on error number -128
		-- Stop: the script undoes its own half-done work (the old Flingport stays)
		do shell script "pkill -TERM -P " & pid & " ; kill -TERM " & pid & " 2>/dev/null; true"
		repeat 50 times
			delay 0.2
			if (do shell script "cat " & quoted form of rcFile) is not "" then exit repeat
		end repeat
		do shell script "rm -f " & quoted form of rcFile
		set progress description to ""
		set progress total steps to 0
		display dialog T("Stopped. The Flingport you had (if any) is unchanged.", "Остановлено. Прежний Flingport (если был) не изменён.") ¬
			with title "Flingport" buttons {"OK"} default button 1 with icon caution
		return
	end try
	do shell script "rm -f " & quoted form of rcFile
	set progress description to ""
	set progress total steps to 0
	set tailText to do shell script "awk '/^== /{buf=\"\"; next} {buf=buf $0 \"\\n\"} END{printf \"%s\", buf}' " & quoted form of logFile & " | tail -12"
	if rc is "0" then
		if scriptName is "install.sh" then
			display dialog T("Done: Flingport is in the menu bar.", "Готово: Flingport в строке меню.") ¬
				with title "Flingport" buttons {"OK"} default button 1 giving up after 8 with icon note
		else
			display dialog T("Flingport removed.", "Flingport удалён.") & return & return & tailText ¬
				with title "Flingport" buttons {"OK"} default button 1 with icon note
		end if
	else
		set r to display dialog T("It didn't work (code " & rc & ").", "Не получилось (код " & rc & ").") & return & return & tailText ¬
			with title "Flingport" buttons {T("Show log", "Показать лог"), "OK"} default button 2 with icon stop
		if button returned of r is not "OK" then do shell script "open -R " & quoted form of logFile
	end if
end runScript

on tilde(p, home)
	if p starts with home then return "~/" & text ((length of home) + 1) thru -1 of p
	return p
end tilde

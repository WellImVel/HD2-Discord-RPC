"""Язык интерфейса: русский текст -> английский или украинский, выбор языка."""
import ctypes
import os

# ---------------- Язык интерфейса ----------------
# Тексты в коде написаны по-русски и обёрнуты в T(): при языке "en" берётся перевод из EN_TEXT,
# при "uk" из UK_TEXT (hd2rpc/i18n_uk.py). Если перевода нет, остаётся русский текст.
LANGUAGES = ("ru", "en", "uk")
LANG = "ru"
EN_TEXT = {}                    # заполняется ниже (русский текст -> английский)
UK_TEXT = {}                    # заполняется из i18n_uk.py (русский текст -> украинский)


def T(text):
    if LANG == "en":
        return EN_TEXT.get(text, text)
    if LANG == "uk":
        return UK_TEXT.get(text, text)
    return text


EN_TEXT.update({
    'Войти': 'Log in',
    'Войти…': 'Log in…',
    'Выйти': 'Log out',
    'Вход в VRChat': 'VRChat login',
    'Вход в VRChat выполнен: %s': 'Logged in to VRChat: %s',
    'Вход в VRChat не выполнен': 'Not logged in to VRChat',
    'Вход выполнен: %s': 'Logged in: %s',
    'Вы вышли из VRChat': 'Logged out of VRChat',
    'Картинка мира (нужен вход)': 'World image (login needed)',
    'Код двухфакторной защиты VRChat (из приложения-аутентификатора, из письма или резервный):': 'VRChat two-factor code (from the authenticator app, from the email, or a backup code):',
    'Логин или e-mail': 'Username or e-mail',
    'Пароль': 'Password',
    'Не удалось войти: %s': 'Could not log in: %s',
    'Неверный код.': 'Wrong code.',
    'Неверный логин или пароль.': 'Wrong username or password.',
    'Нужно только ради картинки мира и максимума игроков. Используется неофициальный API VRChat: VRChat его не поддерживает, так что на свой риск. Пароль не сохраняется. Остаётся только ключ сессии в %APPDATA%\\hd2_rpc\\vrc_session.json (никому его не отправляйте).': 'Only needed for the world image and the player limit. This uses the unofficial VRChat API: VRChat does not support it, so use it at your own risk. The password is not saved. Only a session key stays in %APPDATA%\\hd2_rpc\\vrc_session.json (do not send it to anyone).',

    'Без игры': 'No game',
    'Экран': 'Screen',
    'Программа': 'Program',
    'Другие игры': 'Other games',
    'Helldivers 2': 'Helldivers 2',
    'VRChat': 'VRChat',
    'Включить': 'Enable',
    'Мир в «Играет в…»': 'World as "Playing…"',
    'Тип инстанса и игроки': 'Instance type and players',
    'Платформа (VR / Desktop)': 'Platform (VR / Desktop)',
    'Мир в приватных инстансах': 'World in private instances',
    'Кнопка «Присоединиться»': '"Join" button',
    'Время в этом мире': 'Time in this world',
    'Обложка VRChat из Steam': 'VRChat cover from Steam',
    'Своя картинка: ключ или ссылка': 'Own image: key or link',
    'Папка логов VRChat': 'VRChat log folder',
    'Сейчас: VRChat не запущена': 'Now: VRChat is not running',
    'Сейчас: VRChat запущена, мир не определён (меню или загрузка)': 'Now: VRChat is running, world unknown (menu or loading)',
    'Сейчас: %s · %s #%s · игроков: %d': 'Now: %s · %s #%s · players: %d',
    'Режимы': 'Modes',
    'Вкладка и режим Helldivers 2': 'Helldivers 2 tab and mode',
    'Выключено: вкладки «Helldivers 2» и «Экран» скрыты, игру программа не отслеживает. Остальное (VRChat, другие игры, «Без игры») работает как раньше. Не забудьте «Сохранить».': 'Off: the "Helldivers 2" and "Screen" tabs are hidden and the game is not tracked. Everything else (VRChat, other games, "No game") works as before. Do not forget to Save.',
    'Пример: когда запустите VRChat, здесь будет ваш настоящий мир.': 'Example: once VRChat is running, your real world will be shown here.',
    'VRChat: между мирами': 'VRChat: between worlds',
    'Приватный мир': 'Private world',
    'Мир загружается': 'Loading world',
    'игроков: %d': 'players: %d',
    'игроков: %d из %d': 'players: %d of %d',
    'Присоединиться': 'Join',
    'VRChat найден': 'VRChat found',

    'Заголовок': 'Title',
    'Подпись': 'Subtitle',
    'Видно в шапке окна, в заголовке окна и в подсказке значка трея. Пусто = стандартное. Не влияет на то, что видят в Discord.': 'Shown in the window header, the window title and the tray icon tooltip. Empty = default. Does not change what people see in Discord.',
    'Кастомизация…': 'Customization…',
    'Кастомизация': 'Customization',
    'Иконка программы': 'Program icon',
    'Выбрать…': 'Choose…',
    'Сбросить': 'Reset',
    'Значок окна, трея и ярлыка в меню Пуск. Файл hd2_rpc.exe в Проводнике свою иконку не меняет: она вшита при сборке.': 'Icon of the window, tray and Start Menu shortcut. The hd2_rpc.exe file in Explorer keeps its own icon: it is baked in at build time.',
    'Иконка программы обновлена': 'Program icon updated',
    'Иконка программы сброшена': 'Program icon reset',
    'Discord не найден (не запущен, это браузерная версия, или он и программа запущены с разными правами)': 'Discord not found (not running, it is the browser version, or Discord and this program run with different rights)',
    'Discord не принял Application ID, проверьте число': 'Discord rejected the Application ID, check the number',
    'не удалось открыть канал связи с Discord': 'could not open a channel to Discord',
    'Discord закрыл канал связи': 'Discord closed the channel',
    'Discord не ответил вовремя': 'Discord did not answer in time',
    'ошибка со стороны Discord': "error on Discord's side",
    'неизвестная ошибка': 'unknown error',
    'Windows не умеет сам запускать программу при старте игры, но это умеет Steam.\n1. Скопируйте строку ниже кнопкой «Скопировать».\n2. В Steam: Библиотека → Helldivers 2 → правый клик → Свойства →\n    Общие → Параметры запуска. Вставьте строку туда.\n3. Теперь при запуске игры из Steam программа стартует сама (свёрнутой в трей).\n\nЕсли вы переместите exe в другую папку, откройте это окно снова и вставьте\nновую строку. Если игра перестала запускаться, очистите поле параметров запуска.': 'Windows cannot start a program when a game starts, but Steam can.\n1. Copy the line below with the "Copy" button.\n2. In Steam: Library → Helldivers 2 → right click → Properties →\n    General → Launch options. Paste the line there.\n3. Now the program starts by itself (minimized to the tray) when you launch the game from Steam.\n\nIf you move the exe to another folder, open this window again and paste\nthe new line. If the game stops launching, clear the launch options field.',
    'Показывать кнопки': 'Show buttons',
    'Определять «на корабле» или «в миссии»': 'Detect "on the ship" or "in a mission"',
    'Таймер идёт заново при смене «корабль / миссия»': 'Restart the timer when switching ship / mission',
    'Счётчик миссий:': 'Mission counter:',
    'Запускать вместе с Windows': 'Start with Windows',
    'Запускаться свёрнутой в трей': 'Start minimized to the tray',
    'Закрываться вместе с игрой': 'Exit together with the game',
    'Картинка персонажа обновлена': 'Character picture updated',
    'Настройки сохранены': 'Settings saved',
    'Название нового профиля\n(в него сохранятся текущие настройки):': 'Name of the new profile\n(the current settings will be saved in it):',
    'Проверка: окно программы скроется на пару секунд, игра выйдет вперёд': 'Check: this window will hide for a couple of seconds and the game will come to the front',
    'Запуск вместе с игрой': 'Start with the game',
    'Распознавание отряда: не хватает numpy/pillow': 'Squad detection: numpy/pillow are missing',
    'Показывать этот профиль, когда игра не запущена': 'Show this profile when the game is not running',
    'Название («Играет в …»)': 'Name ("Playing …")',
    'Первая строка': 'First line',
    'Вторая строка': 'Second line',
    'Большая картинка: ключ | подсказка': 'Large image: key | tooltip',
    'Малая картинка: ключ | подсказка': 'Small image: key | tooltip',
    'Кнопка 1: текст | ссылка': 'Button 1: text | link',
    'Кнопка 2: текст | ссылка': 'Button 2: text | link',
    'Показывать время в игре': 'Show time in game',
    'Показывать таймер': 'Show timer',
    'Показывать группу': 'Show party',
    'Определять по экрану (экспериментально)': 'Detect from the screen (experimental)',
    '● Игра не запущена': '● Game not running',
    '● Discord не подключён': '● Discord not connected',
    'Журнал': 'Log',
    'на корабле': 'on the ship',
    'в миссии': 'in a mission',
    'Предпросмотр: так увидят другие': 'Preview: what others will see',
    'Кнопки видят только другие люди: в своём профиле вы их не увидите.': 'Only other people see the buttons: you will not see them in your own profile.',
    'Профиль выключен: без игры статуса не будет.': 'Profile is off: there will be no status without the game.',
    'Здесь показан пример «в миссии, 3 миссии»: в игре всё определится по экрану.': 'This is an example (in a mission, 3 missions): in the game everything is detected from the screen.',
    'Кнопки выключены галочкой «Показывать кнопки».': 'Buttons are off: see the "Show buttons" checkbox.',
    'Картинка персонажа': 'Character picture',
    'Application ID должен состоять только из цифр.': 'Application ID must contain digits only.',
    'Размер группы: от 1 до 99, и «сейчас» не больше «из».': 'Party size: from 1 to 99, and "now" must not exceed "of".',
    'в игре': 'in game',
    'без игры': 'no game',
    'Профиль: %s': 'Profile: %s',
    'Профиль «%s» сохранён': 'Profile "%s" saved',
    'Последний профиль удалить нельзя.': 'The last profile cannot be deleted.',
    'Профиль «%s» удалён': 'Profile "%s" deleted',
    'Проверка (%s): отряд %d, место: %s. Снимок: %s': 'Check (%s): squad %d, place: %s. Snapshot: %s',
    'Проверка: игра не запущена': 'Check: the game is not running',
    'Проверка: окно игры не найдено': 'Check: game window not found',
    'Параметр запуска скопирован в буфер обмена': 'Launch option copied to the clipboard',
    'Распознавание отряда: окно игры не найдено': 'Squad detection: game window not found',
    'Распознавание отряда: окно игры свёрнуто или слишком маленькое': 'Squad detection: the game window is minimized or too small',
    'нет\nкартинки': 'no\nimage',
    '(%d из %d)': '(%d of %d)',
    'отряд: %s': 'squad: %s',
    '● Игра запущена': '● Game running',
    '● Discord подключён': '● Discord connected',
    'Размер группы должен быть числом.': 'Party size must be a number.',
    'Проверка отряда: число секунд от 5 до 120.': 'Squad check: the number of seconds must be from 5 to 120.',
    'Удалить профиль «%s»?': 'Delete profile "%s"?',
    'Открыть': 'Open',
    'Профиль': 'Profile',
    'Показывать время': 'Show time',
    'Выход': 'Exit',
    'Распознавание отряда: окно игры отдало чёрный кадр, пробую снимок экрана': 'Squad detection: the game window returned a black frame, trying a screen capture',
    'Распознавание отряда: окно игры не на переднем плане, замер пропущен': 'Squad detection: the game window is not in the foreground, measurement skipped',
    'Распознавание отряда: кадр чёрный. Включите в игре режим «Без рамки» или «Оконный» (в полноэкранном снять картинку нельзя)': 'Squad detection: the frame is black. Switch the game to "Borderless" or "Windowed" mode (a fullscreen game cannot be captured)',
    'Распознавание отряда: ошибка: %s': 'Squad detection: error: %s',
    'Введите Application ID (только цифры) и нажмите «Сохранить»': 'Enter the Application ID (digits only) and press "Save"',
    'Сохранить': 'Save',
    'На корабле (2-я строка)': 'On the ship (2nd line)',
    'В миссии (2-я строка)': 'In a mission (2nd line)',
    'Малая иконка: корабль | миссия': 'Small icon: ship | mission',
    'Проверять экран раз в (сек)': 'Check the screen every (sec)',
    'Проверить распознавание': 'Test detection',
    'Пустая иконка = общая из вкладки «В игре». {n} в счётчике = число миссий.\nПрограмма смотрит на экран игры, даже если окно закрыто другими.\nНужен режим «Без рамки» или «Оконный».': 'Empty icon = the common one from the "In game" tab. {n} in the counter = number of missions.\nThe program looks at the game screen even if the window is covered by others.\nBorderless or Windowed mode is required.',
    'Запускаться вместе с игрой (Steam)…': 'Start with the game (Steam)…',
    'Тема': 'Theme',
    '(имя вашего приложения)': '(your application name)',
    'Кнопка %d не покажется: нужны и текст, и ссылка.': 'Button %d will not be shown: both text and link are required.',
    'миссий: %d': 'missions: %d',
    'Изображения': 'Images',
    'Все файлы': 'All files',
    'Не удалось открыть картинку:\n%s': 'Could not open the picture:\n%s',
    'Не удалось сохранить настройки:\n%s': 'Could not save the settings:\n%s',
    'Настройки сохранены, но автозапуск изменить не удалось:\n%s': 'Settings saved, but autostart could not be changed:\n%s',
    'Профиль «%s» уже есть. Перезаписать?': 'Profile "%s" already exists. Overwrite?',
    'не определено': 'unknown',
    'Скопировать': 'Copy',
    'Закрыть': 'Close',
    'Игра закрыта, программа завершает работу': 'The game is closed, the program is exiting',
    'Игра найдена': 'Game found',
    'Игра не запущена, жду...': 'The game is not running, waiting...',
    'Подключено к Discord': 'Connected to Discord',
    'Сейчас в отряде': 'Now in the squad',
    'из': 'of',
    'Свернуть': 'Minimize',
    'Персонаж': 'Character',
    'Выбрать картинку…': 'Choose a picture…',
    'Убрать': 'Remove',
    '(нет pystray/pillow: значка в трее не будет, закрытие окна выключит программу)': '(pystray/pillow are missing: no tray icon, closing the window will exit the program)',
    'Кнопка %d: ссылка должна начинаться с http:// или https://.': 'Button %d: the link must start with http:// or https://.',
    'Профиль «%s», кнопка %d: ссылка должна начинаться с http:// или https://': 'Profile "%s", button %d: the link must start with http:// or https://',
    'Профиль «%s», кнопка %d: нужны и текст, и ссылка, иначе кнопка не покажется': 'Profile "%s", button %d: both text and link are required, otherwise the button will not show',
    'Кнопка %d показывать': 'Show button %d',
    'окно игры': 'game window',
    'снимок экрана': 'screen capture',
    'корабль': 'ship',
    'миссия': 'mission',
    'Не удаётся подключиться к Discord: %s. Повтор через %d сек': 'Cannot connect to Discord: %s. Retrying in %d sec',
    'Память программы: %d МБ': 'Program memory: %d MB',
    'Статус обновлён (%s)': 'Status updated (%s)',
    'Старая версия pypresence: название игры не меняется. Обновите: pip install -U pypresence': 'Old pypresence version: the game name will not change. Update: pip install -U pypresence',
    'ожидание': 'waiting',
    'Ошибка обновления статуса: %s': 'Status update error: %s',
    'Основной': 'Main',
    'Тихий': 'Quiet',
    'Корабль': 'Ship',
    'Миссия': 'Mission',
    'Белая с золотом': 'White and gold',
    'Граффити': 'Graffiti',
    'Малиновая ночь': 'Crimson night',
})

EN_TEXT.update({
    'Проверять при запуске': 'Check on startup',
    'Проверить обновления': 'Check for updates',
    'Проверка обновлений: ссылка не задана (вкладка «Программа»)': 'Update check: no link set ("Program" tab)',
    'Проверка обновлений: ошибка: %s': 'Update check: error: %s',
    'Доступна новая версия %s (у вас %s).%s': 'A new version %s is available (you have %s).%s',
    'Новая версия': 'New version',
    'Открыть страницу загрузки?': 'Open the download page?',
    'У вас последняя версия (%s)': 'You have the latest version (%s)',
})

EN_TEXT.update({
    'Показывать другие игры (когда Helldivers 2 не запущена)': 'Show other games (when Helldivers 2 is not running)',
    'Узнавать игры по каталогу Discord': 'Recognize games via the Discord catalog',
    'Скачать / обновить каталог': 'Download / update catalog',
    'Первая строка ({game} = игра)': 'First line ({game} = game)',
    'Показывать время игры': 'Show play time',
    'В каталоге: %d программ': 'In catalog: %d programs',
    'Угадывать игры по папкам Steam / Epic / GOG, если их нет в каталоге': 'Guess games from Steam / Epic / GOG folders if not in the catalog',
    'Не нашёл exe для «%s», впишите вручную': 'Could not find an exe for "%s", enter it manually',
    'Отмена': 'Cancel',
    'Добавить выбранные': 'Add selected',
    'запущено': 'running',
    'Сейчас': 'Now',
    'Название': 'Name',
    'Выберите программы (Ctrl или Shift для нескольких):': 'Choose programs (Ctrl or Shift for several):',
    'Выбор программ': 'Choose programs',
    'Выбрать…': 'Choose…',
    'Не считать играми': 'Not games',
    'Свой список': 'Your list',
    'Обложка не найдена: %s': 'Cover not found: %s',
    'Обложка найдена: %s': 'Cover found: %s',
    'Брать обложку игры (Steam)': 'Use the game cover (Steam)',
    'Играет в': 'Playing',
    'Обновление скачано, перезапускаю программу': 'Update downloaded, restarting the program',
    'Не удалось установить обновление: %s': 'Could not install the update: %s',
    'Не удалось скачать обновление: %s': 'Could not download the update: %s',
    'Скачиваю обновление...': 'Downloading the update...',
    'Скачать и установить сейчас? Программа перезапустится.': 'Download and install now? The program will restart.',
    'Ставить сами (exe)': 'Auto-install (exe)',
    'Установка: готово': 'Setup: done',
    'Установка: ярлык в меню Пуск создан': 'Setup: Start menu shortcut created',
    'Программа установлена: %s\nСейчас она запустится из новой папки. Скачанный файл можно удалить.': 'The program is installed: %s\nIt will now start from the new folder. You can delete the downloaded file.',
    'Не удалось создать ярлык в меню Пуск.': 'Could not create the Start menu shortcut.',
    'Не удалось скопировать программу: %s': 'Could not copy the program: %s',
    'Не нужно': 'No, thanks',
    'Готово': 'Done',
    'Не устанавливать': 'Do not install',
    'Установить': 'Install',
    'Добавить в меню Пуск': 'Add to the Start menu',
    'Она останется там, где лежит сейчас. Добавить её в меню Пуск?': 'It will stay where it is now. Add it to the Start menu?',
    'Программа обновлена': 'The program was updated',
    'Обзор…': 'Browse…',
    'Настройки хранятся отдельно и не потеряются. Программу можно запускать и без установки.': 'Settings are stored separately and will not be lost. You can also run the program without installing.',
    'Куда поставить программу?': 'Where to install the program?',
    'Установка': 'Installation',
    'Каталог не скачан': 'Catalog not downloaded',
    'Скачиваю...': 'Downloading...',
    'Каталог игр: ошибка: %s': 'Game catalog: error: %s',
    'Каталог игр загружен: %d программ': 'Game catalog downloaded: %d programs',
    'Другая игра: %s': 'Other game: %s',
    'другая игра': 'other game',
    '1. Нажмите кнопку ниже и войдите в свой аккаунт Discord.\n2. Нажмите «New Application» и введите название. Оно покажется в статусе после «Играет в».\n3. Согласитесь с условиями и нажмите «Create».': '1. Press the button below and sign in to your Discord account.\n2. Press "New Application" and type a name. It will be shown in the status after "Playing".\n3. Accept the terms and press "Create".',
    'Application ID сохранится, когда вы нажмёте «Готово». Дальше запустите игру: статус появится сам. Тексты, кнопки, профили и темы можно менять в окне программы. Этот мастер можно открыть снова на вкладке «Программа».': 'The Application ID is saved when you press "Done". Then start a game: the status appears by itself. Texts, buttons, profiles and themes can be changed in the program window. You can open this wizard again on the "Program" tab.',
    'Автопереключение профилей': 'Automatic profile switching',
    'Автопереключение профилей…': 'Automatic profile switching…',
    'Автопереключение: возврат к профилю «%s»': 'Auto-switch: back to profile "%s"',
    'Автопереключение: профиль «%s»': 'Auto-switch: profile "%s"',
    'Большая картинка (ключ)': 'Large image (key)',
    'В файле другой Application ID (%s). Использовать его?': 'The file has a different Application ID (%s). Use it?',
    'Впишите название игры.': 'Enter the game name.',
    'Впишите название программы, например game.exe': 'Enter a program name, for example game.exe',
    'Время нужно писать так: 22:00-06:00': 'Write the time like this: 22:00-06:00',
    'Выберите профиль.': 'Choose a profile.',
    'Далее': 'Next',
    'Добавить': 'Add',
    'Добро пожаловать': 'Welcome',
    'Журнал сохранён: %s': 'Log saved: %s',
    'Игра': 'Game',
    'Импорт профиля': 'Import profile',
    'Импорт профиля…': 'Import profile…',
    'Когда': 'When',
    'Когда запущена программа': 'While a program is running',
    'Мастер настройки…': 'Setup wizard…',
    'Мастер первого запуска': 'First-run wizard',
    'Мастер: Application ID сохранён': 'Wizard: Application ID saved',
    'На странице приложения, на вкладке «General Information», найдите «Application ID» и нажмите «Copy». Вставьте число сюда:': 'On the application page, on the "General Information" tab, find "Application ID" and press "Copy". Paste the number here:',
    'Назад': 'Back',
    'Название профиля:': 'Profile name:',
    'Например: 22:00-06:00 (можно через полночь)': 'Example: 22:00-06:00 (may cross midnight)',
    'Например: game.exe (имя процесса в диспетчере задач)': 'Example: game.exe (process name from Task Manager)',
    'Не удалось прочитать профиль:\n%s': 'Could not read the profile:\n%s',
    'Не удалось сохранить файл:\n%s': 'Could not save the file:\n%s',
    'Нужно число из цифр (обычно 18–19), без пробелов': 'A number made of digits (usually 18–19), no spaces',
    'Открыть сайт Discord': 'Open the Discord website',
    'Открыть страницу приложения': 'Open the application page',
    'По времени': 'By time',
    'Подсказка большой': 'Large image tooltip',
    'Показать статус': 'Show status',
    'Правила смотрятся сверху вниз, работает первое подходящее. Когда не подходит ни одно, возвращается профиль, выбранный вручную. Пока открыто окно программы, профиль не меняется.': 'Rules are checked from top to bottom and the first match wins. When none matches, the profile you chose by hand comes back. While the program window is open and focused, the profile is not changed.',
    'Пропустить': 'Skip',
    'Профиль HD2 Rich Presence': 'HD2 Rich Presence profile',
    'Профиль «%s» загружен из файла': 'Profile "%s" loaded from file',
    'Профиль «%s» сохранён в файл': 'Profile "%s" saved to file',
    'Свои тексты для игры': 'Custom texts for a game',
    'Свои тексты для игры…': 'Custom texts for a game…',
    'Скрыть статус': 'Hide status',
    'Сохранить журнал': 'Save log',
    'Сохранить журнал…': 'Save log…',
    'Статус скрыт': 'Status hidden',
    'Статус снова виден': 'Status visible again',
    'Текст': 'Text',
    'Удалить': 'Delete',
    'Удалить тексты игры': "Delete this game's texts",
    'Условие': 'Condition',
    'Чтобы в статусе была картинка, на странице приложения откройте «Rich Presence» → «Art Assets» и загрузите изображения. Имя файла и есть «ключ»: его вписывают в поля «Большая картинка» и «Малая картинка». Без картинок статус тоже работает. Новые картинки Discord показывает не сразу, иногда через несколько минут.': 'To have a picture in the status, open "Rich Presence" → "Art Assets" on the application page and upload images. The file name is the "key": enter it in the "Large image" and "Small image" fields. The status works without pictures too. Discord may take a few minutes to show new pictures.',
    'Чтобы статус появился в Discord, один раз нужно создать своё приложение на сайте Discord. Это бесплатно и занимает пару минут. Мастер проведёт по шагам.\n\nПароль от Discord программе не нужен: от вас потребуется только номер приложения.': 'To show a status in Discord you need to create your own application on the Discord website once. It is free and takes a couple of minutes. The wizard will walk you through it.\n\nThe program does not need your Discord password, only the application number.',
    'Шаг %d из %d': 'Step %d of %d',
    'Шаг 1. Создайте приложение': 'Step 1. Create an application',
    'Шаг 2. Скопируйте Application ID': 'Step 2. Copy the Application ID',
    'Шаг 3. Картинки (по желанию)': 'Step 3. Pictures (optional)',
    'Экспорт профиля': 'Export profile',
    'Экспорт профиля…': 'Export profile…',
    'Эти тексты показываются только для выбранной игры и главнее общих. Пустое поле берётся из общих настроек вкладки. {game} заменяется названием игры.': "These texts are shown only for the selected game and win over the general ones. An empty field is taken from the tab's general settings. {game} is replaced with the game name.",
    'у релиза нет контрольной суммы (файл hd2_rpc.exe.sha256), обновление отменено': 'the release has no checksum (file hd2_rpc.exe.sha256), update cancelled',
    '● Статус скрыт': '● Status hidden',
    '✓ Похоже на правду': '✓ Looks right',
    'Unity': 'Unity',
    'Обновление до версии %s не запустилось, возвращена прежняя версия (%s). Настройки не тронуты.': 'The update to version %s did not start, the previous version (%s) was restored. Your settings were not touched.',
    'Что нового': "What's new",
    'Версия %s установлена': 'Version %s installed',
    'Заметок о версии у этого релиза нет.': 'This release has no notes.',
    'Страница релиза': 'Release page',
    'Не удалось сделать копию настроек: %s': 'Could not back up the settings: %s',
    'Проекты Unity не найдены. Откройте проект в редакторе (он появится в «Запущенные сейчас») или нажмите «Папка игры или проекта…» и выберите папку проекта или папку, где проекты лежат.': 'No Unity projects found. Open a project in the editor (it will appear under "Running now") or press "Game or project folder…" and choose the project folder or a folder that contains projects.',
    'Unity: собранные игры берут название из папки «…_Data», а проекты и окно редактора идут как unity.exe с названием проекта (для всех окон Unity действует одно название).': 'Unity: built games take their name from the "..._Data" folder, while projects and the editor window go in as unity.exe with the project name (one name applies to all Unity windows).',
    'В выбранном месте не нашёл подходящих программ': 'No suitable programs found in the chosen place',
    'Все процессы': 'All processes',
    'Всё': 'All',
    'Выберите программу': 'Choose a program',
    'Запущенные сейчас': 'Running now',
    'Игровые сервисы': 'Game stores',
    'Источник': 'Source',
    'Ничего не найдено': 'Nothing found',
    'Обновить': 'Refresh',
    'Окно': 'Window',
    'Папка игры или проекта Unity': 'Game folder or Unity project',
    'Папка игры или проекта…': 'Game or project folder…',
    'Программы': 'Programs',
    'Процесс': 'Process',
    'Файл': 'File',
    'Файл .exe…': 'File .exe…',
    'Файл exe': 'Exe file',
    'Видео и музыка из плеера мира': "Video and music from the world's player",
    'Название видео': 'Video title',
    'Смотрит': 'Watching',
    'Слушает': 'Listening',
})


EN_TEXT.update({
    'Автопереключение: статус скрыт': 'Auto-switch: status hidden',
    'Автопереключение: статус снова виден': 'Auto-switch: status visible again',
    'Дни писать так: пн-пт, сб,вс или 1-5. Пусто = каждый день.': 'Write days like this: mon-fri, sat,sun or 1-5. Empty = every day.',
    'Дни': 'Days',
    'Действие': 'Action',
    'Дни: пн-пт, сб,вс или 1-5 (пусто = каждый день). Действие «Скрыть статус» прячет статус из Discord, пока правило подходит.': 'Days: mon-fri, sat,sun or 1-5 (empty = every day). The "Hide status" action hides the status from Discord while the rule matches.',
    'каждый день': 'every day',
    'Пн': 'Mon', 'Вт': 'Tue', 'Ср': 'Wed', 'Чт': 'Thu', 'Пт': 'Fri', 'Сб': 'Sat', 'Вс': 'Sun',
    'Что-то сломалось': 'Something broke',
    'Необработанная ошибка: %s': 'Unhandled error: %s',
    'Что-то пошло не так': 'Something went wrong',
    'Программа продолжает работать, ошибка записана в crash.log. Если она повторяется, сохраните журнал и пришлите его разработчику.': 'The program keeps running and the error was written to crash.log. If it repeats, save the log and send it to the developer.',
    'Полоса прогресса ролика': 'Video progress bar',
    'Карточка': 'Card',
    'Список друзей': 'Friends list',
    'Как у вас': 'As you see it',
    'Так статус выглядит в списке участников сервера и в личных сообщениях.': 'This is how the status looks in the server member list and in direct messages.',
    'Так выглядит у вас: кнопок нет, их видят только другие.': 'This is how it looks to you: no buttons, only others see them.',
    'Перетащенный файл не похож на профиль (.hd2profile)': 'The dropped file does not look like a profile (.hd2profile)',
    'Файлы .hd2profile больше не открываются этой программой': '.hd2profile files no longer open with this program',
    'Файлы .hd2profile теперь открываются этой программой (двойной щелчок)': '.hd2profile files now open with this program (double click)',
    'Не удалось изменить связь с файлами:\n%s': 'Could not change the file association:\n%s',
    'Не открывать .hd2profile этой программой': 'Do not open .hd2profile with this program',
    'Открывать файлы .hd2profile двойным щелчком': 'Open .hd2profile files by double click',
    'Фоновый поток остановлен после повторных ошибок. Перезапустите программу.': 'The background thread stopped after repeated errors. Restart the program.',
    'Фоновый поток упал и запущен заново: см. crash.log': 'The background thread crashed and was restarted: see crash.log',
})


EN_TEXT.update({
    'Логи VRChat не найдены: очистите поле «Папка логов VRChat»': 'VRChat logs not found: clear the "VRChat log folder" field',
    'Сейчас: VRChat запущена, но файлы логов (output_log_*.txt) не найдены. Очистите поле «Папка логов VRChat».': 'Now: VRChat is running, but no log files (output_log_*.txt) were found. Clear the "VRChat log folder" field.',
    'В выбранной папке свежих логов нет, читаю стандартную. Поле «Папка логов VRChat» можно очистить.': 'No recent logs in the chosen folder, reading the default one. You can clear the "VRChat log folder" field.',
})


def system_language():
    """Язык системы: украинский для uk, русский для ru/be, иначе английский. HD2_RPC_LANG=ru|en|uk перекрывает."""
    env = os.environ.get("HD2_RPC_LANG", "").lower()
    if env in LANGUAGES:
        return env
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x22: "uk", 0x19: "ru", 0x23: "ru"}.get(lid, "en")
    except Exception:
        loc = (os.environ.get("LANG") or os.environ.get("LC_ALL") or "").lower()
        if loc.startswith("uk"):
            return "uk"
        return "ru" if loc.startswith(("ru", "be")) else "en"


def set_language(choice):
    """choice: "auto", "ru", "en" или "uk". Возвращает установленный язык."""
    global LANG
    LANG = choice if choice in LANGUAGES else system_language()
    return LANG


from .i18n_uk import UK_TEXT as _UK   # noqa: E402  (после определения словаря, чтобы не было циклического импорта)
UK_TEXT.update(_UK)


# статистика, мини-режим, горячая клавиша, размер персонажа
EN_TEXT.setdefault('< 1 мин', '< 1 min')
EN_TEXT.setdefault('%d ч %02d мин', '%d h %02d min')
EN_TEXT.setdefault('%d мин', '%d min')
EN_TEXT.setdefault('Статистика', 'Statistics')
EN_TEXT.setdefault('Статистика…', 'Statistics…')
EN_TEXT.setdefault('Время', 'Time')
EN_TEXT.setdefault('Игра', 'Game')
EN_TEXT.setdefault('Сегодня', 'Today')
EN_TEXT.setdefault('7 дней', '7 days')
EN_TEXT.setdefault('90 дней', '90 days')
EN_TEXT.setdefault('Миры VRChat', 'VRChat worlds')
EN_TEXT.setdefault('Мир', 'World')
EN_TEXT.setdefault('Был', 'Last visit')
EN_TEXT.setdefault('Времени', 'Time spent')
EN_TEXT.setdefault('Заходов', 'Visits')
EN_TEXT.setdefault('Открыть страницу мира', 'Open world page')
EN_TEXT.setdefault('Вести статистику', 'Keep statistics')
EN_TEXT.setdefault('Закрыть', 'Close')
EN_TEXT.setdefault('Очистить', 'Clear')
EN_TEXT.setdefault('Обновить', 'Refresh')
EN_TEXT.setdefault('Хранится только на этом компьютере.', 'Stored only on this computer.')
EN_TEXT.setdefault('Мир без названия', 'Unnamed world')
EN_TEXT.setdefault('Удалить всю статистику и историю миров?', 'Delete all statistics and world history?')
EN_TEXT.setdefault('Профиль', 'Profile')
EN_TEXT.setdefault('Развернуть', 'Expand')
EN_TEXT.setdefault('Мини-режим', 'Mini mode')
EN_TEXT.setdefault('Не удалось сохранить настройки: %s', 'Could not save settings: %s')
EN_TEXT.setdefault('Горячая клавиша «Скрыть статус»: %s', '“Hide status” hotkey: %s')
EN_TEXT.setdefault('Горячая клавиша %s не включена: не распознана или занята другой программой', 'Hotkey %s is not enabled: not recognized or used by another program')
EN_TEXT.setdefault('Выкл', 'Off')
EN_TEXT.setdefault('Клавиша «Скрыть статус»', '“Hide status” key')
EN_TEXT.setdefault('Компактный', 'Compact')
EN_TEXT.setdefault('Средний', 'Medium')
EN_TEXT.setdefault('Крупный', 'Large')
EN_TEXT.setdefault('Размер', 'Size')

# переключение версий
EN_TEXT.setdefault('Не удалось сохранить копию этой версии: %s', 'Could not save a copy of this version: %s')
EN_TEXT.setdefault('Версии программы', 'Program versions')
EN_TEXT.setdefault('Версии программы…', 'Program versions…')
EN_TEXT.setdefault('Версия', 'Version')
EN_TEXT.setdefault('Откуда', 'Source')
EN_TEXT.setdefault('Старая версия может не знать новых настроек и забыть их. Перед переключением делается копия настроек, а автоустановка обновлений выключается.', 'An older version may not know newer settings and forget them. Settings are backed up before switching, and automatic update installation is turned off.')
EN_TEXT.setdefault('Переключиться', 'Switch')
EN_TEXT.setdefault('Папка с копиями', 'Copies folder')
EN_TEXT.setdefault('Ищу версии на GitHub…', 'Looking for versions on GitHub…')
EN_TEXT.setdefault('GitHub недоступен: %s. Показаны только копии на компьютере.', 'GitHub is unavailable: %s. Only copies on this computer are shown.')
EN_TEXT.setdefault('Переключать версии умеет только hd2_rpc.exe, а не запуск через python.', 'Only hd2_rpc.exe can switch versions, not a run via python.')
EN_TEXT.setdefault('установлена сейчас', 'installed now')
EN_TEXT.setdefault('копия на компьютере', 'copy on this computer')
EN_TEXT.setdefault('Выберите версию в списке.', 'Select a version in the list.')
EN_TEXT.setdefault('Эта версия уже установлена.', 'This version is already installed.')
EN_TEXT.setdefault('Переключиться на версию %s? Программа перезапустится.', 'Switch to version %s? The program will restart.')

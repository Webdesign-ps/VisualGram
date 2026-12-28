# VisualGram: збірка та встановлення на iPhone

VisualGram — **неофіційний** клієнт на основі Telegram iOS. Візуальні функції живуть у **Налаштування → VisualGram** і в окремому, позначеному локальному перегляді власного профілю. Вони не змінюють справжні баланс, підписку, ім’я, статус, подарунки або запис у блокчейні. Вбудовані засоби Telegram для звичайного профілю та покупок не замінено.

## Що потрібне для збірки

- Apple Silicon Mac, macOS 27, **Xcode 27.1** з iPhoneOS SDK, Python 3 і достатньо диска. Windows може підписати/встановити **вже зібраний** IPA, але не зібрати цей клієнт з вихідного коду. Бажано щонайменше 30 GiB вільного простору, повна збірка може потребувати більше.
- Оригінальна ревізія Telegram iOS: [`4334a025cfdfcbf10ed5d98d5f07914797e7c19f`](https://github.com/TelegramMessenger/Telegram-iOS/commit/4334a025cfdfcbf10ed5d98d5f07914797e7c19f), версія 13.5; версію та SHA-256 Bazel 9.2.0 фіксує `versions.json`. Не вимикай перевірки.
- Власні `api_id` і `api_hash`, створені для свого застосунку через [офіційний портал Telegram](https://my.telegram.org/apps). Це не платний ключ і не код входу; **не публікуй значення і не надсилай їх у чат**. Не використовуй ключі штатного Telegram, чужі акаунти або `UpGiwGram.ipa` як джерело компонентів.

У корені **модифікованого** checkout на Mac:

```sh
git submodule sync --recursive
git submodule update --init --recursive --jobs 4
python3 tools/visualgram/build.py preflight
```

Передай `VISUALGRAM_API_ID` / `VISUALGRAM_API_HASH` через приватні змінні середовища свого shell; не записуй їх у репозиторій, історію shell або файли, які бачитимуть інші. Не копіюй build checkout з `build-input/`, Bazel-кеші або повні build logs: там можуть бути значення конфігурації. В IPA і симуляторному застосунку Telegram API credentials закомпільовано для роботи клієнта, тому розглядай файл як приватний. Якщо треба повернутися до чистих файлів, створюй окремий checkout для збірок. Налаштуй унікальний, стабільний `VISUALGRAM_BUNDLE_ID`, наприклад `com.example.visualgram.client`; при оновленні його не змінюй.

```sh
# Нативний застосунок для iOS Simulator, без iPhone IPA
python3 tools/visualgram/build.py simulator --build-number 1 --output "$HOME/VisualGram-simulator-1"
# Нативний arm64 пакет-кандидат на перепідпис AltStore Classic/SideStore
python3 tools/visualgram/build.py sideload --build-number 1 --output "$HOME/VisualGram-device-1"
```

Для повної developer signing збірки використай `signed --codesigning-info /шлях/до/власних/профілів` і `VISUALGRAM_TEAM_ID`. Підтримується лише справжня Apple identity й надані Apple provisioning profiles для твого bundle ID. Потрібні App Group, APNs та профілі для ввімкнених розширень; не завантажуй сертифікати/паролі в GitHub. Режим персонального перепідписання не використовує Apple identity в CI, не пакує APNs, Watch або app extensions. Вбудований ad-hoc підпис лише декларує запит App Group для інструмента, який **потім** підпише пакет справжнім Apple профілем.

### GitHub Actions

У власному форку/репозиторії встанови в GitHub Actions **Secrets** `VISUALGRAM_API_ID`, `VISUALGRAM_API_HASH`, за потреби **Variable** `VISUALGRAM_BUNDLE_ID`. У вкладці **Actions → VisualGram native iOS → Run workflow** вибери `simulator` або `sideload`. Ранер [xcode-27](https://github.com/actions/runner-images/blob/main/images/macos/xcode-27-arm64-Readme.md) для arm64 у перевіреному образі описує точну 27.1; preflight відхиляє неправильну версію. [Стандартний публічний ранер](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) безкоштовний, але workflow **не вивантажує бінарник у публічному репозиторії**. Для приватного результату використовуй свій Mac або приватний контрольований раннер; стандартний hosted у приватному репозиторії запускай лише після перевірки безкоштовного залишку й нульового бюджету. Для приватної збірки, якщо згода на зберігання є, вручну відміть upload. Workflow не створює Releases і не публікує нічого автоматично. Немає гарантії, що стандартному hosted ранеру вистачить диска або часу.

## Windows: встановлення лише після успішної збірки

1. Порівняй `SHA256SUMS` із результатом PowerShell:

   ```powershell
   Get-FileHash -Algorithm SHA256 .\VisualGram-Sideload-Candidate.ipa
   ```

   Якщо хеш не збігається, зупинись. Хеш перевіряє передачу файлу, не доводить безпечність, і після перепідписання зміниться.
2. Обери один інсталятор: [AltStore Classic для Windows](https://faq.altstore.io/altstore-classic/how-to-install-altstore-windows) або [SideStore](https://docs.sidestore.io/docs/installation/install). Завантажуй з офіційних інструкцій, ввімкни Developer Mode на iPhone, якщо просить iOS. AltStore Classic вимагає AltServer для підпису/оновлень; SideStore має окреме налаштування локальної мережі/VPN для власного підписування. Це не сервер VisualGram і не механізм Telegram-авторизації.
3. У **My Apps → +** вибери перевірений IPA; підписуєш власним Apple Account, без Jailbreak. Не відключай перевірку підпису, не підставляй чужі профілі та не запускай референсний IPA.
4. Якщо інсталятор/VisualGram показує відсутній App Group, invalid entitlement або upstream Error 2, не обходь захист і не вводь Telegram номер. Перевір фактичний підпис та надання власного App Group. Штатний Telegram iOS вимагає групу `group.<фактичний bundle ID>`. Штатний AltStore узгоджено додає суфікс команди до bundle і групи; зміна розширених параметрів Bundle ID у SideStore може зламати відповідність. Це перевірка на реальному iPhone, а не гарантія.
5. Для першого входу використовуй **лише свій тестовий Telegram-акаунт**. Не запрошуй основний акаунт, не вводь облікові дані в сторонні сервіси. Apple free personal signing має обмеження [Apple](https://developer.apple.com/help/account/basics/about-your-developer-account) і [SideStore](https://docs.sidestore.io/docs/faq.html); підпис треба періодично оновлювати (типово до 7 днів). Push-повідомлення, системні розширення, віджети, Watch, App Store In-App Purchase та Universal Links не обіцяються в free-сайдлоаді; користуйся офіційним застосунком для функцій, які залежать від цих можливостей. VisualGram не реєструє системні схеми `tg:` / `ton:`, щоб не перехоплювати посилання основного застосунку.

### Оновлення

Збери нову ревізію з вищим `--build-number`, тим самим bundle ID та власним Apple team/сайнером. Перевір SHA, вибери IPA як оновлення **без видалення** старого застосунку, виконай Refresh. Перезапуск і оновлення мають залишити локальний файл із налаштуваннями; захищений файл навмисно виключений із резервного копіювання. Після видалення застосунку, зміни Bundle ID або переходу на другого сайнера дані не гарантуються. Реальне оновлення підтверджується на тому самому iPhone з тим самим підписом.

### Обов'язкова перевірка перед використанням

- Simulator: перший запуск, відкриття власних Settings, dark/light, українська/англійська, попередній перегляд і реальні анімаційні кадри, apply/pin/edit/delete/reset, перезапуск.
- iPhone 13 / iOS 27.0.1: реальне встановлення, правильні entitlements, холодний запуск, app group, вхід тестовим акаунтом, обмін повідомленнями з дозволеним тестовим контактом, повторний запуск, оновлення.
- Тест мережі: захопити тільки метадані доменів/з'єднань без вимкнення TLS. Локальне редагування не повинне створювати серверних записів. Отримання оригінальних Telegram-подарунків/анімацій використовує штатне читання сервісу, а не сторонній сервер VisualGram. Штатні сервісні залежності Telegram не перевірено динамічно на цій платформі.
- Зберегти Xcode/iOS версии, SHA-256 IPA, результат запуску та список непідтверджених функцій. Наявність коду, Linux тестів або green YAML не означає, що IPA встановлено або що клієнт безпечний без додаткових перевірок.

### Вихідний код та ліцензії

Зберігай оригінальні ліцензії та notices upstream і залежностей. При розповсюдженні бінарника додай відповідний вихідний код і конфігурацію збірки без секретів, як вимагають застосовні ліцензії. Штатний логотип Telegram не використовується для VisualGram. Референсний IPA не є складовою збірки.

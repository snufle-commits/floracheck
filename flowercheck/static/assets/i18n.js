/* Три языка панели: казахский, русский, английский. Выбор хранится в браузере.
 * Разметка: data-i18n (текст), data-i18n-ph (placeholder), data-i18n-aria (aria-label).
 * Каждая строка словаря — [русский, казахский, английский]. */
const I18n = (() => {
  const LANGS = ["ru", "kk", "en"];
  // казахских форматов чисел и дат в части браузеров нет (получается 12-15 и 21,070) — берём привычные в Казахстане
  const LOCALES = { ru: "ru-RU", kk: "ru-RU", en: "en-GB" };
  let saved = null;
  try { saved = localStorage.getItem("fc.lang"); } catch {}
  const lang = LANGS.includes(saved) ? saved : "ru";
  const col = LANGS.indexOf(lang);

  const D = {
    // меню и общее
    "nav.overview": ["Обзор", "Шолу", "Overview"],
    "nav.today": ["Сегодня к выдаче", "Бүгін беріледі", "Due today"],
    "nav.orders": ["Заказы", "Тапсырыстар", "Orders"],
    "nav.analytics": ["Аналитика", "Аналитика", "Analytics"],
    "nav.ai": ["ИИ-анализ", "ЖИ талдауы", "AI analysis"],
    "nav.board": ["Доска заказов", "Тапсырыстар тақтасы", "Order board"],
    "nav.users": ["Сотрудники", "Қызметкерлер", "Staff"],
    "nav.menu": ["Меню", "Мәзір", "Menu"],
    "nav.sections": ["Разделы", "Бөлімдер", "Sections"],
    "logout": ["Выйти", "Шығу", "Log out"],
    "language": ["Язык", "Тіл", "Language"],
    "theme": ["Тема", "Тақырып", "Theme"],
    "theme.light": ["Светлая", "Жарық", "Light"],
    "theme.dark": ["Тёмная", "Қараңғы", "Dark"],
    "refresh": ["Обновить", "Жаңарту", "Refresh"],
    "close": ["Закрыть", "Жабу", "Close"],
    "loading": ["Загрузка…", "Жүктелуде…", "Loading…"],
    "empty": ["Пусто", "Бос", "Empty"],
    "updated": ["Обновлено {time}", "Жаңартылды {time}", "Updated {time}"],
    "export": ["Выгрузить CSV", "CSV жүктеу", "Export CSV"],
    "err.load": ["Не удалось загрузить данные: {msg}", "Деректер жүктелмеді: {msg}", "Could not load data: {msg}"],
    "err.session": ["Не удалось проверить вход: {msg}", "Кіруді тексеру мүмкін болмады: {msg}", "Could not check sign-in: {msg}"],
    "err.expired": ["Сессия истекла", "Сессия аяқталды", "Session expired"],
    "err.status": ["Ошибка {code}", "Қате {code}", "Error {code}"],

    "role.florist": ["Флорист", "Флорист", "Florist"],
    "role.manager": ["Менеджер", "Менеджер", "Manager"],
    "role.admin": ["Администратор", "Әкімші", "Administrator"],

    "status.new": ["Новый", "Жаңа", "New"],
    "status.assembling": ["Собирается", "Жиналуда", "Assembling"],
    "status.ready": ["Готов", "Дайын", "Ready"],
    "status.courier": ["У курьера", "Курьерде", "With courier"],
    "status.done": ["Выполнен", "Орындалды", "Completed"],
    "status.cancelled": ["Отменён", "Бас тартылды", "Cancelled"],

    // периоды и показатели
    "period": ["Период", "Кезең", "Period"],
    "period.today": ["Сегодня", "Бүгін", "Today"],
    "period.7": ["7 дней", "7 күн", "7 days"],
    "period.30": ["30 дней", "30 күн", "30 days"],
    "period.90": ["90 дней", "90 күн", "90 days"],
    "period.all": ["Всё время", "Барлық уақыт", "All time"],
    "kpi.revenue": ["Выручка", "Түсім", "Revenue"],
    "kpi.orders": ["Заказов", "Тапсырыс саны", "Orders"],
    "kpi.avg": ["Средний чек", "Орташа чек", "Average order"],
    "kpi.unpaid": ["Не оплачено", "Төленбеген", "Unpaid"],
    "kpi.active": ["В работе сейчас", "Қазір орындалуда", "In progress"],
    "kpi.delivery": ["С доставкой", "Жеткізумен", "With delivery"],
    "kpi.prev": ["к прошлому периоду", "өткен кезеңмен салыстырғанда", "vs previous period"],
    "kpi.noCancelled": ["без отменённых", "бас тартылғандарсыз", "excluding cancelled"],
    "kpi.cancelled": ["отменено: {n}", "бас тартылды: {n}", "cancelled: {n}"],
    "kpi.perOrder": ["на один заказ", "бір тапсырысқа", "per order"],
    "kpi.allTime": ["{orders} за всё время", "барлық уақытта {orders}", "{orders}, all time"],
    "kpi.activeSub": ["новые, сборка, готовы, у курьера", "жаңа, жиналуда, дайын, курьерде", "new, assembling, ready, with courier"],
    "kpi.pickupRest": ["остальное — самовывоз", "қалғаны — өзі алып кетеді", "the rest is pickup"],

    // разделы
    "days.title": ["Выручка по дням", "Күндер бойынша түсім", "Revenue by day"],
    "days.revenue": ["Выручка", "Түсім", "Revenue"],
    "days.orders": ["Заказы", "Тапсырыстар", "Orders"],
    "statuses.title": ["Статусы заказов", "Тапсырыс күйлері", "Order statuses"],
    "statuses.hint": ["за период", "кезең бойынша", "for the period"],
    "items.title": ["Популярные позиции", "Танымал тауарлар", "Popular items"],
    "items.pcs": ["шт", "дана", "pcs"],
    "items.empty": ["Нет заказов за период", "Бұл кезеңде тапсырыс жоқ", "No orders in this period"],
    "hours.title": ["Когда заказывают", "Қашан тапсырыс береді", "When people order"],
    "hours.hint": ["по часам оформления", "рәсімдеу сағаты бойынша", "by hour placed"],
    "week.title": ["По дням недели", "Апта күндері бойынша", "By weekday"],
    "week.days": ["Пн,Вт,Ср,Чт,Пт,Сб,Вс", "Дс,Сс,Ср,Бс,Жм,Сб,Жс", "Mon,Tue,Wed,Thu,Fri,Sat,Sun"],
    "people.title": ["Постоянные клиенты", "Тұрақты клиенттер", "Regular customers"],
    "people.hint": ["по сумме заказов", "тапсырыс сомасы бойынша", "by order total"],
    "people.empty": ["Имена клиентов ещё не встречались", "Клиент аттары әлі кездеспеген", "No customer names yet"],
    "people.last": ["последний {date}", "соңғысы {date}", "last {date}"],
    "today.hint": ["{orders}, по времени доставки", "{orders}, жеткізу уақыты бойынша", "{orders}, by delivery time"],
    "today.noTime": ["без времени", "уақыты жоқ", "no time"],

    // таблица и карточка
    "search": ["Поиск: клиент, адрес, телефон, №", "Іздеу: клиент, мекенжай, телефон, №", "Search: customer, address, phone, №"],
    "search.label": ["Поиск по заказам", "Тапсырыстардан іздеу", "Search orders"],
    "allStatuses": ["Все статусы", "Барлық күйлер", "All statuses"],
    "pay.any": ["Любая оплата", "Кез келген төлем", "Any payment"],
    "pay.yes": ["Оплачены", "Төленген", "Paid"],
    "pay.no": ["Не оплачены", "Төленбеген", "Unpaid"],
    "pay.label": ["Оплата", "Төлем", "Payment"],
    "paid": ["оплачен", "төленді", "paid"],
    "unpaid": ["не оплачен", "төленбеген", "unpaid"],
    "th.num": ["№", "№", "№"],
    "th.created": ["Оформлен", "Рәсімделді", "Placed"],
    "th.customer": ["Клиент", "Клиент", "Customer"],
    "th.items": ["Состав", "Құрамы", "Items"],
    "th.delivery": ["Доставка", "Жеткізу", "Delivery"],
    "th.status": ["Статус", "Күйі", "Status"],
    "th.total": ["Сумма", "Сомасы", "Total"],
    "pickup": ["самовывоз", "өзі алып кетеді", "pickup"],
    "delivery": ["доставка", "жеткізу", "delivery"],
    "rows.empty": ["Заказов не найдено", "Тапсырыс табылмады", "No orders found"],
    "rows.more": ["Показать ещё {n}", "Тағы {n} көрсету", "Show {n} more"],
    "order": ["Заказ №{id}", "Тапсырыс №{id}", "Order №{id}"],
    "order.label": ["Карточка заказа", "Тапсырыс картасы", "Order details"],
    "order.fail": ["Не удалось открыть заказ: {msg}", "Тапсырысты ашу мүмкін болмады: {msg}", "Could not open the order: {msg}"],
    "order.recipient": ["Получатель", "Алушы", "Recipient"],
    "order.comment": ["Комментарий", "Түсініктеме", "Comment"],
    "order.card": ["Открытка", "Ашықхат", "Greeting card"],
    "order.item": ["Позиция", "Тауар", "Item"],
    "order.qty": ["Кол-во", "Саны", "Qty"],
    "order.sum": ["Итого", "Барлығы", "Total"],
    "order.history": ["История", "Тарихы", "History"],
    "order.payment": ["Оплата: {value}", "Төлем: {value}", "Payment: {value}"],
    "order.whatsapp": ["Написать в WhatsApp", "WhatsApp-қа жазу", "Message on WhatsApp"],

    // доска
    "board.title": ["Доска заказов", "Тапсырыстар тақтасы", "Order board"],
    "board.help": ["Перетащите карточку в другую колонку или откройте её и выберите статус. Изменения сразу видят бот и общий чат.",
      "Картаны басқа бағанға сүйреңіз немесе ашып, күйін таңдаңыз. Өзгерісті бот пен ортақ чат бірден көреді.",
      "Drag a card to another column, or open it and pick a status. The bot and the team chat see changes at once."],
    "board.search": ["Поиск: №, клиент, телефон, адрес, состав", "Іздеу: №, клиент, телефон, мекенжай, құрамы", "Search: №, customer, phone, address, items"],
    "board.unpaid": ["Не оплачены", "Төленбеген", "Unpaid"],
    "board.today": ["К выдаче сегодня", "Бүгін берілетін", "Due today"],
    "board.finished": ["Завершённые за", "Аяқталғандар", "Finished within"],
    "board.d1": ["сегодня", "бүгін", "today"],
    "board.move": ["Перевести в статус", "Күйін өзгерту", "Move to"],
    "board.markPaid": ["Отметить оплату", "Төленді деп белгілеу", "Mark as paid"],
    "board.unmarkPaid": ["Снять оплату", "Төлемді алып тастау", "Mark as unpaid"],
    "board.paidOn": ["№{id}: оплачен", "№{id}: төленді", "№{id}: paid"],
    "board.paidOff": ["№{id}: оплата снята", "№{id}: төлем алынып тасталды", "№{id}: marked unpaid"],
    "board.noName": ["Без имени", "Аты жоқ", "No name"],
    "board.age": ["с момента оформления", "рәсімделгеннен бері", "since placed"],
    "age.min": ["{n} мин", "{n} мин", "{n} min"],
    "age.h": ["{n} ч", "{n} сағ", "{n} h"],
    "age.d": ["{n} дн", "{n} күн", "{n} d"],

    // ИИ
    "ai.title": ["ИИ-анализ продаж", "Сатылымды ЖИ талдауы", "AI sales analysis"],
    "ai.local": ["Qwen на этом компьютере, данные не уходят в интернет", "Qwen осы компьютерде, деректер интернетке жіберілмейді", "Qwen runs on this computer, data stays offline"],
    "ai.model": ["{model} на этом компьютере, данные не уходят в интернет", "{model} осы компьютерде, деректер интернетке жіберілмейді", "{model} runs on this computer, data stays offline"],
    "ai.intro": ["Модель прочитает показатели за выбранный период и предложит, что сделать. Цифры считает программа, модель только делает выводы.",
      "Модель таңдалған кезеңнің көрсеткіштерін оқып, не істеу керегін ұсынады. Сандарды бағдарлама есептейді, модель тек қорытынды жасайды.",
      "The model reads the figures for the selected period and suggests what to do. The program calculates the numbers; the model only draws conclusions."],
    "ai.run": ["Проанализировать период", "Кезеңді талдау", "Analyse period"],
    "ai.running": ["Анализирую…", "Талдап жатырмын…", "Analysing…"],
    "ai.meta": ["Период: {period}, {sec} с. Проверяйте выводы по цифрам в «Обзоре».", "Кезең: {period}, {sec} с. Қорытындыларды «Шолу» бөліміндегі сандармен тексеріңіз.", "Period: {period}, {sec} s. Check the conclusions against the figures in Overview."],
    "ai.fail": ["Не удалось получить анализ: {msg}", "Талдау алынбады: {msg}", "Could not get the analysis: {msg}"],

    // сотрудники
    "users.filter": ["Фильтр", "Сүзгі", "Filter"],
    "users.pending": ["Ждут подтверждения", "Растауды күтуде", "Awaiting approval"],
    "users.all": ["Все", "Барлығы", "All"],
    "users.employee": ["Сотрудник", "Қызметкер", "Employee"],
    "users.phone": ["Телефон", "Телефон", "Phone"],
    "users.role": ["Роль", "Рөлі", "Role"],
    "users.created": ["Создан", "Құрылды", "Created"],
    "users.lastLogin": ["Последний вход", "Соңғы кіру", "Last sign-in"],
    "users.actions": ["Действия", "Әрекеттер", "Actions"],
    "users.matrix": ["Что может каждая роль", "Әр рөл не істей алады", "What each role can do"],
    "users.matrixHint": ["права проверяет сервер на каждом запросе", "құқықтарды сервер әр сұрауда тексереді", "the server checks permissions on every request"],
    "users.f1": ["заказы на сегодня", "бүгінгі тапсырыстар", "today's orders"],
    "users.f2": ["список и карточка заказа", "тапсырыстар тізімі мен картасы", "order list and details"],
    "users.m1": ["всё, что у флориста", "флористе бардың бәрі", "everything a florist can do"],
    "users.m2": ["выручка, графики, клиенты", "түсім, графиктер, клиенттер", "revenue, charts, customers"],
    "users.m3": ["выгрузка в CSV", "CSV-ге жүктеу", "CSV export"],
    "users.a1": ["всё, что у менеджера", "менеджерде бардың бәрі", "everything a manager can do"],
    "users.a2": ["подтверждение заявок, роли", "өтінімдерді растау, рөлдер", "approving requests, roles"],
    "users.a3": ["блокировка и удаление", "бұғаттау және жою", "blocking and deleting"],
    "users.st.pending": ["Ждёт подтверждения", "Растауды күтуде", "Awaiting approval"],
    "users.st.active": ["Активен", "Белсенді", "Active"],
    "users.st.blocked": ["Заблокирован", "Бұғатталған", "Blocked"],
    "users.you": ["это вы", "бұл сіз", "that's you"],
    "users.selfRole": ["Свою роль может изменить только другой администратор", "Өз рөліңізді тек басқа әкімші өзгерте алады", "Only another administrator can change your role"],
    "users.confirm": ["Подтвердить", "Растау", "Approve"],
    "users.reject": ["Отклонить", "Қабылдамау", "Reject"],
    "users.block": ["Заблокировать", "Бұғаттау", "Block"],
    "users.unblock": ["Разблокировать", "Бұғаттан шығару", "Unblock"],
    "users.delete": ["Удалить", "Жою", "Delete"],
    "users.askReject": ["Отклонить заявку «{name}» ({login})? Это нельзя отменить.", "«{name}» ({login}) өтінімін қабылдамау керек пе? Мұны қайтару мүмкін емес.", "Reject the request from “{name}” ({login})? This cannot be undone."],
    "users.askDelete": ["Удалить учётную запись «{name}» ({login})? Это нельзя отменить.", "«{name}» ({login}) есептік жазбасын жою керек пе? Мұны қайтару мүмкін емес.", "Delete the account “{name}” ({login})? This cannot be undone."],
    "users.rejected": ["Заявка отклонена", "Өтінім қабылданбады", "Request rejected"],
    "users.deleted": ["Учётная запись удалена", "Есептік жазба жойылды", "Account deleted"],
    "users.roleChanged": ["Роль изменена: {role}", "Рөл өзгертілді: {role}", "Role changed: {role}"],
    "users.approved": ["{name}: доступ открыт", "{name}: қолжетімділік ашылды", "{name}: access granted"],
    "users.restored": ["Доступ восстановлен", "Қолжетімділік қалпына келтірілді", "Access restored"],
    "users.blockedDone": ["Заблокирован, все его сессии закрыты", "Бұғатталды, барлық сессиясы жабылды", "Blocked, all their sessions are closed"],
    "users.noPending": ["Новых заявок нет", "Жаңа өтінім жоқ", "No new requests"],
    "users.none": ["Сотрудников пока нет", "Әзірге қызметкер жоқ", "No staff yet"],
    "users.loadFail": ["Не удалось загрузить сотрудников: {msg}", "Қызметкерлерді жүктеу мүмкін болмады: {msg}", "Could not load staff: {msg}"],

    // вход и регистрация
    "auth.login": ["Вход", "Кіру", "Sign in"],
    "auth.loginTitle": ["Вход в панель", "Панельге кіру", "Sign in to the panel"],
    "auth.loginLead": ["Войдите под своей учётной записью сотрудника.", "Қызметкердің есептік жазбасымен кіріңіз.", "Use your staff account."],
    "auth.checking": ["Проверяем вход…", "Кіру тексерілуде…", "Checking sign-in…"],
    "auth.username": ["Логин", "Логин", "Username"],
    "auth.password": ["Пароль", "Құпиясөз", "Password"],
    "auth.password2": ["Повторите пароль", "Құпиясөзді қайталаңыз", "Repeat password"],
    "auth.show": ["Показать пароль", "Құпиясөзді көрсету", "Show password"],
    "auth.hide": ["Скрыть пароль", "Құпиясөзді жасыру", "Hide password"],
    "auth.submit": ["Войти", "Кіру", "Sign in"],
    "auth.noAccount": ["Нет учётной записи?", "Есептік жазбаңыз жоқ па?", "No account?"],
    "auth.register": ["Зарегистрироваться", "Тіркелу", "Register"],
    "auth.regTitle": ["Регистрация сотрудника", "Қызметкерді тіркеу", "Staff registration"],
    "auth.regLead": ["Заполните анкету, администратор магазина подтвердит доступ.", "Сауалнаманы толтырыңыз, дүкен әкімшісі қолжетімділікті растайды.", "Fill in the form; the shop administrator will approve access."],
    "auth.fullName": ["ФИО", "Аты-жөні", "Full name"],
    "auth.namePh": ["Айгерим Сапарова", "Айгерім Сапарова", "Aigerim Saparova"],
    "auth.userHint": ["латиница, цифры, точка, дефис, _", "латын әріптері, сандар, нүкте, дефис, _", "Latin letters, digits, dot, hyphen, _"],
    "auth.phone": ["Телефон", "Телефон", "Phone"],
    "auth.optional": ["необязательно", "міндетті емес", "optional"],
    "auth.rules": ["Требования к паролю", "Құпиясөзге қойылатын талаптар", "Password requirements"],
    "auth.r.length": ["не короче 8 символов", "кемінде 8 таңба", "at least 8 characters"],
    "auth.r.letter": ["буква", "әріп", "a letter"],
    "auth.r.digit": ["цифра", "сан", "a digit"],
    "auth.r.login": ["без логина внутри", "ішінде логин жоқ", "does not contain the username"],
    "auth.roleLegend": ["Роль в магазине", "Дүкендегі рөлі", "Role in the shop"],
    "auth.d.florist": ["Заказы на сегодня и состав букетов", "Бүгінгі тапсырыстар мен гүл шоқтарының құрамы", "Today's orders and bouquet contents"],
    "auth.d.manager": ["Плюс выручка, аналитика и выгрузка", "Оған қоса түсім, аналитика және жүктеу", "Plus revenue, analytics and export"],
    "auth.d.admin": ["Плюс управление сотрудниками", "Оған қоса қызметкерлерді басқару", "Plus staff management"],
    "auth.send": ["Отправить заявку", "Өтінім жіберу", "Send request"],
    "auth.haveAccount": ["Уже есть учётная запись?", "Есептік жазбаңыз бар ма?", "Already have an account?"],
    "auth.sent": ["Заявка отправлена", "Өтінім жіберілді", "Request sent"],
    "auth.toLogin": ["Перейти ко входу", "Кіру бетіне өту", "Go to sign-in"],
    "auth.done": ["{name}, заявка на роль «{role}» у администратора. Как только он подтвердит доступ, войдите с логином {login}.",
      "{name}, «{role}» рөліне өтінім әкімшіге жіберілді. Ол растаған соң {login} логинімен кіріңіз.",
      "{name}, your request for the “{role}” role is with the administrator. Once approved, sign in as {login}."],
    "auth.enterLogin": ["Введите логин", "Логинді енгізіңіз", "Enter your username"],
    "auth.enterPassword": ["Введите пароль", "Құпиясөзді енгізіңіз", "Enter your password"],
    "auth.signing": ["Входим…", "Кіріп жатырмыз…", "Signing in…"],
    "auth.sending": ["Отправляем…", "Жіберілуде…", "Sending…"],
    "auth.createAdmin": ["Создать администратора", "Әкімші жасау", "Create administrator"],
    "auth.firstUser": ["Вы первый сотрудник: учётная запись сразу станет администратором. Остальных вы подтвердите сами.",
      "Сіз бірінші қызметкерсіз: есептік жазбаңыз бірден әкімші болады. Қалғандарын өзіңіз растайсыз.",
      "You are the first user, so this account becomes the administrator. You will approve everyone else."],
    "auth.noAdmin": ["Администратора ещё нет. Первую учётную запись создают на компьютере магазина (http://127.0.0.1) или командой python -m flowercheck.users create-admin.",
      "Әкімші әлі жоқ. Алғашқы есептік жазба дүкен компьютерінде (http://127.0.0.1) немесе python -m flowercheck.users create-admin командасымен жасалады.",
      "There is no administrator yet. Create the first account on the shop computer (http://127.0.0.1) or run python -m flowercheck.users create-admin."],
    "auth.approval": ["После отправки заявку подтвердит администратор, тогда можно будет войти.", "Өтінімді жібергеннен кейін оны әкімші растайды, содан соң кіре аласыз.", "An administrator approves the request, then you can sign in."],
    "v.name": ["Укажите имя и фамилию", "Аты мен тегіңізді көрсетіңіз", "Enter your first and last name"],
    "v.nameChars": ["Только буквы, пробел, дефис и апостроф", "Тек әріптер, бос орын, дефис және апостроф", "Letters, spaces, hyphens and apostrophes only"],
    "v.min3": ["Не короче 3 символов", "Кемінде 3 таңба", "At least 3 characters"],
    "v.userChars": ["Латиница, цифры, точка, дефис и _", "Латын әріптері, сандар, нүкте, дефис және _", "Latin letters, digits, dot, hyphen and _"],
    "v.phone": ["Номер в формате +7 7XX XXX XX XX", "Нөмір +7 7XX XXX XX XX түрінде болуы керек", "Use the format +7 7XX XXX XX XX"],
    "v.min8": ["Не короче 8 символов", "Кемінде 8 таңба", "At least 8 characters"],
    "v.letterDigit": ["Нужны буква и цифра", "Әріп пен сан қажет", "Needs a letter and a digit"],
    "v.hasLogin": ["Пароль не должен содержать логин", "Құпиясөзде логин болмауы керек", "The password must not contain the username"],
    "v.simple": ["Слишком простой пароль", "Құпиясөз тым қарапайым", "This password is too simple"],
    "v.match": ["Пароли не совпадают", "Құпиясөздер сәйкес емес", "Passwords do not match"],
    "v.role": ["Выберите роль", "Рөлді таңдаңыз", "Choose a role"],
  };

  /* сообщения сервера приходят по-русски — переводим известные, остальные показываем как есть */
  const SERVER = {
    "Неверный логин или пароль": ["Логин немесе құпиясөз қате", "Wrong username or password"],
    "Учётная запись ждёт подтверждения администратора": ["Есептік жазба әкімшінің растауын күтуде", "The account is awaiting administrator approval"],
    "Учётная запись заблокирована. Обратитесь к администратору": ["Есептік жазба бұғатталған. Әкімшіге хабарласыңыз", "The account is blocked. Contact an administrator"],
    "Этот логин уже занят": ["Бұл логин бос емес", "This username is taken"],
    "Проверьте поля формы": ["Форма өрістерін тексеріңіз", "Check the form fields"],
    "Проверьте данные": ["Деректерді тексеріңіз", "Check the data"],
    "Войдите в систему": ["Жүйеге кіріңіз", "Please sign in"],
    "Недостаточно прав для этого действия": ["Бұл әрекетке құқығыңыз жеткіліксіз", "You do not have permission for this"],
    "Доступ закрыт": ["Қолжетімділік жабық", "Access denied"],
    "Нет CSRF-токена — обновите страницу": ["Бетті жаңартыңыз", "Refresh the page"],
    "Сессия истекла — войдите снова": ["Сессия аяқталды, қайта кіріңіз", "Session expired, sign in again"],
    "Заказ не найден": ["Тапсырыс табылмады", "Order not found"],
    "Заказ уже в этом статусе": ["Тапсырыс қазірдің өзінде осы күйде", "The order already has this status"],
    "Отменить заказ или вернуть отменённый может только менеджер": ["Тапсырыстан бас тартуды тек менеджер жасай алады", "Only a manager can cancel or restore an order"],
    "Сотрудник не найден": ["Қызметкер табылмады", "Employee not found"],
    "Свою роль и доступ может изменить только другой администратор": ["Өз рөліңізді тек басқа әкімші өзгерте алады", "Only another administrator can change your access"],
    "Нельзя убрать последнего администратора": ["Соңғы әкімшіні алып тастауға болмайды", "The last administrator cannot be removed"],
    "ИИ-анализ выключен": ["ЖИ талдауы өшірулі", "AI analysis is turned off"],
    "Модель уже готовит анализ — подождите несколько секунд": ["Модель талдау жасап жатыр, бірнеше секунд күтіңіз", "The model is already working, wait a few seconds"],
    "За этот период нет заказов — анализировать нечего": ["Бұл кезеңде тапсырыс жоқ", "No orders in this period to analyse"],
    "Ollama не запущена": ["Ollama іске қосылмаған", "Ollama is not running"],
    "Ollama не запущена — откройте приложение Ollama на этом компьютере": ["Ollama іске қосылмаған, осы компьютерде Ollama қолданбасын ашыңыз", "Ollama is not running, open the Ollama app on this computer"],
    "Модель не ответила вовремя — попробуйте ещё раз": ["Модель уақытында жауап бермеді, қайталап көріңіз", "The model timed out, try again"],
    "Обязательное поле": ["Міндетті өріс", "Required field"],
    "Неверное значение": ["Қате мән", "Invalid value"],
    "Латинские буквы, цифры, точка, дефис и _; начинается с буквы или цифры": ["Латын әріптері, сандар, нүкте, дефис және _; әріптен немесе саннан басталады", "Latin letters, digits, dot, hyphen and _; starts with a letter or digit"],
    "Нужны хотя бы одна буква и одна цифра": ["Кемінде бір әріп пен бір сан қажет", "Needs at least one letter and one digit"],
    "Слишком простой пароль — его подберут первым": ["Құпиясөз тым қарапайым", "This password is too easy to guess"],
  };

  function t(key, params = {}) {
    const entry = D[key];
    const text = entry ? entry[col] : key;
    return text.replace(/\{(\w+)\}/g, (m, name) => name in params ? String(params[name]) : m);
  }

  /* «5 заказов», «1 order», «3 тапсырыс» */
  function orders(n) {
    if (lang === "kk") return `${n} тапсырыс`;
    if (lang === "en") return `${n} ${n === 1 ? "order" : "orders"}`;
    const m10 = n % 10, m100 = n % 100;
    const word = m10 === 1 && m100 !== 11 ? "заказ" : m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20) ? "заказа" : "заказов";
    return `${n} ${word}`;
  }

  function server(message) {
    if (!message || lang === "ru") return message;
    const known = SERVER[message];
    if (known) return known[col - 1];
    const same = Object.values(D).find(entry => entry[0] === message);
    if (same) return same[col];
    let m;
    if ((m = message.match(/^Слишком много попыток\. Повторите через (\d+) мин\.$/))) {
      return lang === "kk" ? `Әрекет тым көп. ${m[1]} минуттан кейін қайталаңыз.` : `Too many attempts. Try again in ${m[1]} min.`;
    }
    if (message.startsWith("Заказ уже передвинули")) return lang === "kk" ? "Тапсырыстың күйі өзгеріп қойған" : "The order has already been moved";
    return message;
  }

  function setLang(next) {
    try { localStorage.setItem("fc.lang", next); } catch {}
    location.reload();
  }

  /* переключатель ҚАЗ / РУС / ENG */
  function switcher() {
    const box = document.createElement("div");
    box.className = "lang";
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", t("language"));
    for (const [code, label] of [["kk", "ҚАЗ"], ["ru", "РУС"], ["en", "ENG"]]) {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = label; b.lang = code;
      b.setAttribute("aria-pressed", String(code === lang));
      b.addEventListener("click", () => setLang(code));
      box.append(b);
    }
    return box;
  }

  function apply(root = document) {
    document.documentElement.lang = lang;
    root.querySelectorAll("[data-i18n]").forEach(e => { e.textContent = t(e.dataset.i18n); });
    root.querySelectorAll("[data-i18n-ph]").forEach(e => { e.placeholder = t(e.dataset.i18nPh); });
    root.querySelectorAll("[data-i18n-aria]").forEach(e => { e.setAttribute("aria-label", t(e.dataset.i18nAria)); });
    root.querySelectorAll("[data-theme-switch]").forEach(e => { e.replaceChildren(Theme.switcher(t)); });
    root.querySelectorAll("[data-lang-switch]").forEach(e => { e.replaceChildren(switcher()); });
  }

  apply();
  return { lang, locale: LOCALES[lang], t, orders, server, switcher, apply };
})();

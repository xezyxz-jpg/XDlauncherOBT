// Tab Switching Logic
const navBtns = document.querySelectorAll('.nav-btn');
const screens = document.querySelectorAll('.screen');

navBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        const target = btn.dataset.target;

        navBtns.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');

        screens.forEach(s => {
            s.classList.remove('active');
            if (s.id === target) s.classList.add('active');
        });
    });
});

// RAM Slider logic
const ramSlider = document.getElementById('ram-slider');
const ramValue = document.getElementById('ram-value');

if (ramSlider && ramValue) {
    ramSlider.addEventListener('input', (e) => {
        const val = e.target.value;
        ramValue.textContent = `${val} MB`;
        eel.save_settings({ ram: parseInt(val, 10) });
    });
}

//// Window controls - кнопки "закрыть" и "свернуть" в интерфейсе
//document.getElementById('close-btn').addEventListener('click', () => {
//    window.close(); // Or eel.close_app()
//});
//
//document.getElementById('minimize-btn').addEventListener('click', () => {
//    eel.minimize_window();
//});

// Play logic
const playBtn = document.getElementById('play-btn');
const statusText = document.getElementById('status-text');
const progressBar = document.getElementById('progress-bar');
const loginOverlay = document.getElementById('login-overlay');

let modpackName = 'KsuSerVer Season 2';
//let gameVersion = '1.21.1';

// Custom dropdown logic
function initCustomSelect() {
    const wrapper = document.getElementById('custom-version-select');
    if (!wrapper) return;
    const select = wrapper.querySelector('.custom-select');
    const trigger = wrapper.querySelector('.custom-select-trigger');
    const triggerText = wrapper.querySelector('.custom-select-text');
    const optionsContainer = wrapper.querySelector('.custom-options');

    trigger.addEventListener('click', (e) => {
        e.stopPropagation();
        select.classList.toggle('open');
    });
    document.addEventListener('click', () => select.classList.remove('open'));

    wrapper._setOptions = function(versions, savedVersion) {
        optionsContainer.innerHTML = '';
        versions.forEach((version, i) => {
            const opt = document.createElement('div');
            opt.className = 'custom-option';
            opt.textContent = `${version.name} (${version.minecraft_version})`;
            opt.dataset.value = version.name;
            if (version.name === savedVersion || i === 0) {
                opt.classList.add('selected');
                triggerText.textContent = opt.textContent;
                modpackName = version.name;
            }
            opt.addEventListener('click', (e) => {
                e.stopPropagation();
                optionsContainer.querySelectorAll('.custom-option').forEach(o => o.classList.remove('selected'));
                opt.classList.add('selected');
                triggerText.textContent = opt.textContent;
                modpackName = version.name;
                document.querySelectorAll('.version-tile').forEach(tile => tile.classList.toggle('selected', tile.dataset.versionName === modpackName));
                eel.save_settings({ selected_version: version.name });
                select.classList.remove('open');
                add_log(`Версия выбрана: ${version.name}`);
            });
            optionsContainer.appendChild(opt);
        });
    };
    wrapper._setLoading = function(text) {
        triggerText.textContent = text;
        optionsContainer.innerHTML = '';
    };
}

playBtn?.addEventListener('click', async () => {
    if (playBtn.classList.contains('disabled')) return;
    playBtn.classList.add('disabled');
    playBtn.style.opacity = '0.5';
    statusText.textContent = "Инициализация...";
    progressBar.style.width = '5%';
    add_log('Передаю команду запуска Minecraft ' + modpackName);
    try {
        // Eel proxies are invoked with the final () to actually send the call to Python.
        await eel.start_launch(modpackName)();
    } catch (error) {
        add_log('Не удалось запустить процесс лаунчера: ' + (error?.message || error));
        statusText.textContent = 'Ошибка запуска лаунчера';
        playBtn.classList.remove('disabled');
        playBtn.style.opacity = '1';
    }
});

// Login UI handlers
function showLogin() {
    loginOverlay.classList.remove('hidden');
}

const loginBtn = document.getElementById('login-btn');
loginBtn.addEventListener('click', async () => {
    const email = document.getElementById('email-input').value;
    const pass = document.getElementById('pass-input').value;
    const totp = document.getElementById('totp-input') ? document.getElementById('totp-input').value : null;
    if (!email || !pass) {
        alert('Введите почту и пароль!');
        return;
    }
    loginBtn.textContent = 'Входим...';
    loginBtn.style.opacity = '0.5';
    add_log(`Попытка входа: ${email}`);
    const result = await eel.login(email, pass, totp)(); // If TOTP is visible/exists, pass it too
    if (result.success) {
        add_log(`Вход выполнен: ${result.username}`);
        loginOverlay.classList.add('hidden');
        refreshSavedAccounts();
        statusText.textContent = `Привет, ${result.username}!`;
        loginBtn.textContent = 'ВОЙТИ';
        loginBtn.style.opacity = '1';
    } else {
        add_log(`Ошибка входа: ${result.error}`);
        alert(result.error);
        loginBtn.textContent = 'ВОЙТИ В АККАУНТ';
        loginBtn.style.opacity = '1';
    }
});

// Вход по нику без Ely.by. Это офлайн-профиль Minecraft.
const offlineLoginBtn = document.getElementById('offline-login-btn');
offlineLoginBtn?.addEventListener('click', async () => {
    const nickname = document.getElementById('offline-nickname-input')?.value.trim();
    if (!nickname) {
        alert('Введи свой Minecraft-ник.');
        return;
    }
    offlineLoginBtn.disabled = true;
    offlineLoginBtn.textContent = 'ПОДКЛЮЧАЕМ...';
    try {
        const result = await eel.offline_login(nickname)();
        if (!result.success) {
            alert(result.error || 'Не удалось войти по нику.');
            return;
        }
        loginOverlay.classList.add('hidden');
        onLoginSuccess(result.username);
        add_log('Выполнен офлайн-вход по нику.');
    } finally {
        offlineLoginBtn.disabled = false;
        offlineLoginBtn.textContent = 'ИГРАТЬ ПО НИКУ (ОФЛАЙН)';
    }
});

// Expose functions to Python
eel.expose(update_status);
function update_status(text, progress = null) {
    if (text) {
        add_log(`[STATUS] ${text}`);
        statusText.style.opacity = '0';
        setTimeout(() => {
            statusText.textContent = text;
            statusText.style.opacity = '1';

            // Re-enable button on error or final step
            const lowerText = text.toLowerCase();
            if (lowerText.includes("ошибка") || text.includes("Запустите") || text.includes("Запуск")) {
                playBtn.classList.remove('disabled');
                playBtn.style.opacity = '1';
            }
        }, 150);
    }
    if (progress !== null) {
        progressBar.style.width = `${progress}%`;
        if (progress >= 100) {
            playBtn.classList.remove('disabled');
            playBtn.style.opacity = '1';
        }
    }
}

eel.expose(add_log);
function add_log(text) {
    const logContainer = document.getElementById('status-log');
    if (!logContainer) return;
    const logLine = document.createElement('div');
    logLine.className = 'log-line';
    const time = new Date().toLocaleTimeString();
    logLine.innerHTML = `<span class="log-time">[${time}]</span> <span class="log-text">${text}</span>`;
    logContainer.appendChild(logLine);
    logContainer.scrollTop = logContainer.scrollHeight;
    if (logContainer.childNodes.length > 50) {
        logContainer.removeChild(logContainer.firstChild);
    }
}

// Initial load
async function init() {
    const settings = await eel.get_settings()();
    const coordinateConsent = document.getElementById('xd-share-coordinates');
    if (coordinateConsent) {
        coordinateConsent.checked = settings.share_coordinates === true;
        coordinateConsent.addEventListener('change', async () => {
            const enabled = coordinateConsent.checked;
            eel.save_settings({ share_coordinates: enabled });
            try {
                const result = await eel.set_xd_coordinate_sharing(enabled)();
                if (!result?.success) add_log('Не удалось применить настройку координат: ' + (result?.error || 'ошибка'));
                else add_log(enabled ? 'Показ координат друзьям разрешён.' : 'Показ координат друзьям отключён.');
            } catch (error) {
                add_log('Ошибка настройки приватности: ' + (error?.message || error));
            }
        });
    }
    if (settings.ram && ramSlider && ramValue) {
        ramSlider.value = settings.ram;
        ramValue.textContent = `${settings.ram} MB`;
    }
    const pathInput = document.getElementById('current-path');
    if (settings.path && pathInput) {
        pathInput.value = settings.path;
    }
    const installMethodWrapper = document.getElementById('custom-install-method-select');
    if (installMethodWrapper && settings.install_method) {
        installMethodWrapper._setValue(settings.install_method);
    }
    loadVersions(settings); // Pre-load versions in background
    refreshSavedAccounts();
    const autoToggle=document.getElementById('auto-update-toggle'); if(autoToggle) autoToggle.checked=settings.auto_update!==false;
    const fullscreenToggle=document.getElementById('fullscreen-toggle'); if(fullscreenToggle) fullscreenToggle.checked=!!settings.fullscreen;
    const jvmInput=document.getElementById('jvm-args-input'); if(jvmInput) jvmInput.value=settings.jvm_args||'';
    if(settings.auto_update!==false) setTimeout(checkLauncherUpdates,1800);
    //    eel.get_versions_list()(); - заменено строкой выше
    // Save manually edited path
    if (pathInput) {
        pathInput.onchange = () => {
            const newPath = pathInput.value.trim();
            if (newPath) {
                eel.save_settings({ path: newPath });
                add_log(`Путь вручную изменен на: ${newPath}`);
            }
        };
    }
    // Delay autologin slightly to ensure stable connection
    setTimeout(async () => {
        if (settings.auth_type === 'offline' && settings.offline_username) {
            update_status("Загрузка офлайн-профиля...", 80);
            const result = await eel.offline_login(settings.offline_username)();
            if (result.success) onLoginSuccess(result.username);
            else { alert(result.error); showLogin(); }
        } else if (settings.username && settings.password) {
            update_status("Авто-логин...", 80);
            add_log("Попытка автологина...");
            const result = await eel.login(settings.username, settings.password)();
            if (result.success) {
                add_log(`Автологин успешен: ${result.username}`);
                onLoginSuccess(result.username);
            } else {
                add_log(`Автологин не удался: ${result.error}`);
                update_status("");
                showLogin();
            }
        } else {
            showLogin();
        }
    }, 1000);
}

document.getElementById('browse-btn')?.addEventListener('click', async () => {
    const path = await eel.pick_folder()();
    if (path) {
        const pathInput = document.getElementById('current-path');
        if (pathInput) pathInput.value = path;
        eel.save_settings({ path });
        add_log(`Путь изменен через обзор: ${path}`);
    }
});

// Update Modpack Button
const updateBtn = document.getElementById('update-btn');
if (updateBtn) {
    updateBtn.addEventListener('click', () => {
        if (updateBtn.classList.contains('disabled')) return;
        updateBtn.classList.add('disabled');
        updateBtn.textContent = "ЗАГРУЗКА...";
        add_log("Запуск принудительного обновления модпака...");
        eel.update_modpack(modpackName)();
        // Reset button after some time or via a status check
        // For now, we'll let the user wait for the status text to finish
        setTimeout(() => {
            updateBtn.classList.remove('disabled');
            updateBtn.textContent = "ТОЛЬКО МОДПАК";
        }, 10000); // 10s cooldown/buffer
    });
}

const updateFullBtn = document.getElementById('update-full-btn');
if (updateFullBtn) {
    updateFullBtn.addEventListener('click', () => {
        if (updateFullBtn.classList.contains('disabled')) return;
        updateFullBtn.classList.add('disabled');
        updateFullBtn.textContent = "ЗАГРУЗКА...";
        add_log("Запуск принудительного обновления модпака...");
        eel.full_update(modpackName)();
        // Reset button after some time or via a status check
        // For now, we'll let the user wait for the status text to finish
        setTimeout(() => {
            updateFullBtn.classList.remove('disabled');
            updateFullBtn.textContent = "ПОЛНОСТЬЮ";
        }, 10000); // 10s cooldown/buffer
    });
}

// Logout Logic
const logoutModal = document.getElementById('logout-modal');
const logoutBtn = document.getElementById('logout-btn');
const confirmLogout = document.getElementById('confirm-logout');
const cancelLogout = document.getElementById('cancel-logout');

logoutBtn?.addEventListener('click', () => logoutModal?.classList.remove('hidden'));

cancelLogout?.addEventListener('click', () => logoutModal?.classList.add('hidden'));

confirmLogout?.addEventListener('click', async () => {
    logoutModal?.classList.add('hidden');
    await eel.save_settings({ username: "", password: "" })();
    loginOverlay?.classList.remove('hidden');
    if (statusText) statusText.textContent = "Войдите в аккаунт";
    const emailInput = document.getElementById('email-input');
    const passwordInput = document.getElementById('pass-input');
    if (emailInput) emailInput.value = "";
    if (passwordInput) passwordInput.value = "";
});

// External links
document.getElementById('reg-link')?.addEventListener('click', (event) => {
    event.preventDefault();
    eel.open_url('https://account.ely.by/register');
});

// Modrinth Content Logic
let currentRPPage = 1;
let currentRPQuery = '';
let currentModrinthType = 'resourcepack'; // or 'shader'
const RP_LIMIT = 12;

const rpSearchInput = document.getElementById('rp-search-input');
const rpGrid = document.getElementById('rp-grid');
const rpPagination = document.getElementById('rp-pagination');
const subTabs = document.querySelectorAll('.sub-tab');

// Tab switching inside search screen
subTabs.forEach(tab => {
    tab.onclick = () => {
        if (tab.classList.contains('active')) return;

        subTabs.forEach(t => t.classList.remove('active'));
        tab.classList.add('active');

        currentModrinthType = tab.dataset.type;
        currentRPPage = 1;
        loadResourcePacks();
    };
});

// Debounce for search
let searchTimeout;
if (rpSearchInput) {
    rpSearchInput.addEventListener('input', (e) => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(() => {
            currentRPQuery = e.target.value;
            currentRPPage = 1;
            loadResourcePacks();
        }, 500);
    });
}

// Подгрузка ресурспаков с модринта
async function loadResourcePacks() {
    if (!rpGrid) return;
    add_log(`Загрузка ${currentModrinthType === 'shader' ? 'шейдеров' : 'ресурспаков'}...`);
    rpGrid.innerHTML = '<div class="status-msg">Синхронизация базы Modrinth...</div>';
    rpPagination.innerHTML = '';
//    gameVersion = '1.21.1'; // динамическая подгрузка версий
//    const versions = await eel.get_versions_list()();
//    for (let i = 0; i < versions.length; i++) {
//        if (versions[i].name === modpackName) {
//            gameVersion = versions[i].minecraft_version;
//            break;
//        }
//    }
    // Fetch from backend
    const result = await eel.search_modrinth(currentRPQuery, modpackName, currentModrinthType, currentRPPage)();
    if (result.error) {
        rpGrid.innerHTML = `<div class="status-msg" style="color: #ef4444;">Ошибка: ${result.error}</div>`;
        return;
    }
    renderRPPagination(result.total_hits || 0);
    if (!result.hits || result.hits.length === 0) {
        rpGrid.innerHTML = '<div class="status-msg">Ничего не найдено :(</div>';
        return;
    }
    renderRPCards(result.hits);
}

// Карточки модринта
function renderRPCards(hits) {
    rpGrid.innerHTML = '';
    hits.forEach(hit => {
        const card = document.createElement('div');
        card.className = 'rp-card glass';
        // Smarter download formatting
        let downloads = hit.downloads;
        if (downloads >= 1000000) {
            downloads = (downloads / 1000000).toFixed(1).replace(/\.0$/, '') + 'M';
        } else if (downloads >= 1000) {
            downloads = (downloads / 1000).toFixed(1).replace(/\.0$/, '') + 'k';
        }
        card.innerHTML = `
            <img src="${hit.icon_url || 'https://placehold.co/400x400?text=No+Icon'}" class="rp-thumb" alt="${hit.title}">
            <div class="rp-info">
                <h3 title="${hit.title}">${hit.title}</h3>
                <p title="${hit.description}">${hit.description}</p>
            </div>
            <div class="rp-meta">
                <span title="Скачиваний">📥 ${downloads}</span>
                <button class="primary-btn install-btn" data-id="${hit.project_id}" style="padding: 8px 15px; font-size: 0.7rem;">Установить</button>
            </div>
        `;
        const installBtn = card.querySelector('.install-btn');
        installBtn.onclick = async () => {
            installBtn.textContent = '...';
            installBtn.classList.add('disabled');
            const folder = currentModrinthType === 'shader' ? 'shaderpacks' : 'resourcepacks'; // Determine target folder
            const res = await eel.install_modrinth(hit.project_id, modpackName, folder)();
            if (res.success) {
                installBtn.textContent = 'ГОТОВО!';
                installBtn.style.background = '#22c55e';
                add_log(`${currentModrinthType === 'shader' ? 'Шейдер' : 'Пак'} установлен: ${res.filename}`);
            } else {
                installBtn.textContent = 'ОШИБКА';
                installBtn.style.background = '#ef4444';
                add_log(`Ошибка: ${res.error}`);
                setTimeout(() => {
                    installBtn.textContent = 'Установить';
                    installBtn.style.background = '';
                    installBtn.classList.remove('disabled');
                }, 2000);
            }
        };
        rpGrid.appendChild(card);
    });
}

function renderRPPagination(totalHits) {
    rpPagination.innerHTML = '';
    const totalPages = Math.min(Math.ceil(totalHits / RP_LIMIT), 20); // Cap at 20 pages for stability
    if (totalPages <= 1) return;
    const maxVisible = 5;
    let startPage = Math.max(1, currentRPPage - 2);
    let endPage = Math.min(totalPages, startPage + maxVisible - 1);
    if (endPage - startPage < maxVisible - 1) {
        startPage = Math.max(1, endPage - maxVisible + 1);
    }
    for (let i = startPage; i <= endPage; i++) {
        const btn = document.createElement('button');
        btn.className = `page-btn ${i === currentRPPage ? 'active' : ''}`;
        btn.textContent = i;
        btn.onclick = () => {
            if (currentRPPage === i) return;
            currentRPPage = i;
            loadResourcePacks();
            // Scroll content to top
            document.querySelector('.content').scrollTop = 0;
        };
        rpPagination.appendChild(btn);
    }
}

// Trigger load on screen switch
navBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        if (btn.getAttribute('data-target') === 'rp-screen') {
            loadResourcePacks();
        }
    });
});

function onLoginSuccess(username) {
    refreshSavedAccounts();
    statusText.textContent = `Привет, ${username}!`;
    update_status("Готов к запуску", 0);
    add_log(`Вход выполнен: ${username}`);
}

// Загрузка версий при старте
async function loadVersions(settings) {
    const wrapper = document.getElementById('custom-version-select');
    if (!wrapper) return;
    try {
        const versions = await eel.get_versions_list()();
        if (!versions || versions.length === 0) {
            wrapper._setLoading('Нет версий');
            return;
        }
        const savedVersion = settings.selected_version || null;
        wrapper._setOptions(versions, savedVersion);
        const tiles = document.querySelectorAll('.version-tile');
        function syncTiles() {
            tiles.forEach(tile => tile.classList.toggle('selected', tile.dataset.versionName === modpackName));
        }
        tiles.forEach(tile => {
            tile.addEventListener('click', () => {
                const option = Array.from(document.querySelectorAll('#custom-version-options .custom-option')).find(item => item.dataset.value === tile.dataset.versionName);
                if (option) option.click();
                syncTiles();
            });
        });
        syncTiles();
        console.log(`Loaded ${versions.length} versions`);
    } catch (error) {
        console.error('Ошибка загрузки версий:', error);
        wrapper._setLoading('Ошибка загрузки');
    }
}

// Custom dropdown logic for installation method
function initInstallMethodSelect() {
    const wrapper = document.getElementById('custom-install-method-select');
    if (!wrapper) return;
    const select = wrapper.querySelector('.custom-select');
    const trigger = wrapper.querySelector('.custom-select-trigger');
    const triggerText = wrapper.querySelector('.custom-select-text');
    const optionsContainer = wrapper.querySelector('.custom-options');

    trigger.addEventListener('click', (e) => {
        e.stopPropagation();
        select.classList.toggle('open');
    });
    document.addEventListener('click', () => select.classList.remove('open'));

    const options = optionsContainer.querySelectorAll('.custom-option');
    options.forEach(opt => {
        opt.addEventListener('click', (e) => {
            e.stopPropagation();
            options.forEach(o => o.classList.remove('selected'));
            opt.classList.add('selected');
            triggerText.textContent = opt.textContent;
            const value = opt.dataset.value;
            eel.save_settings({ install_method: value });
            select.classList.remove('open');
            add_log(`Способ установки изменен на: ${opt.textContent}`);
        });
    });

    wrapper._setValue = function(value) {
        const opt = Array.from(options).find(o => o.dataset.value === value);
        if (opt) {
            options.forEach(o => o.classList.remove('selected'));
            opt.classList.add('selected');
            triggerText.textContent = opt.textContent;
        }
    };
}

// Обработчики событий
document.addEventListener('DOMContentLoaded', () => {
    initCustomSelect();
    initInstallMethodSelect();
});

init();


/* Account switching */
async function refreshSavedAccounts(){
    const select=document.getElementById('saved-accounts');
    if(!select) return;
    try{
        const accounts=await eel.get_accounts()();
        select.innerHTML='<option value="">Выбери аккаунт</option>';
        accounts.forEach(account=>{
            const option=document.createElement('option');
            option.value=account.username; option.textContent=account.username;
            select.appendChild(option);
        });
    }catch(error){console.warn('Не удалось получить аккаунты',error);}
}
document.getElementById('switch-account-btn')?.addEventListener('click',async()=>{
    const username=document.getElementById('saved-accounts').value;
    if(!username){alert('Сначала выбери сохранённый аккаунт');return;}
    const button=document.getElementById('switch-account-btn');
    button.disabled=true; button.textContent='Входим...';
    try{
        const result=await eel.switch_account(username)();
        if(result.success){statusText.textContent='Аккаунт: '+result.username;add_log('Переключён аккаунт: '+result.username);}
        else alert(result.error||'Не удалось переключить аккаунт');
    }catch(error){alert(String(error));}
    button.disabled=false; button.textContent='Переключить';
});


/* Launcher extras */
document.getElementById('install-fabric-api-btn')?.addEventListener('click',async()=>{
    const button=document.getElementById('install-fabric-api-btn'), output=document.getElementById('fabric-api-result');
    button.disabled=true; output.textContent='Проверяю совместимую сборку Fabric API...';
    try{const result=await eel.install_fabric_api(modpackName)();output.textContent=result.success?'Установлено: '+result.filename:(result.error||'Ошибка установки');}
    catch(error){output.textContent='Ошибка: '+error;}
    button.disabled=false;
});
for(const [id,action] of [['export-modpack-btn','export'],['import-modpack-btn','import']]){
    document.getElementById(id)?.addEventListener('click',async()=>{
        const output=document.getElementById('modpack-result'),button=document.getElementById(id);
        button.disabled=true;output.textContent=action==='export'?'Создаю ZIP сборки...':'Выбери ZIP-файл сборки...';
        try{const result=await eel[action==='export'?'export_modpack':'import_modpack'](modpackName)();output.textContent=result.success?(action==='export'?'Сборка сохранена: ':'Сборка импортирована: ')+(result.path||result.filename):(result.error||'Операция отменена');}
        catch(error){output.textContent='Ошибка: '+error;}
        button.disabled=false;
    });
}
document.getElementById('assistant-send-btn')?.addEventListener('click',async()=>{
    const input=document.getElementById('assistant-question'),messages=document.getElementById('assistant-messages'),question=input.value.trim();
    if(!question)return;
    const user=document.createElement('div');user.className='assistant-message user';user.textContent=question;messages.appendChild(user);input.value='';
    const answer=document.createElement('div');answer.className='assistant-message';answer.textContent='Думаю...';messages.appendChild(answer);messages.scrollTop=messages.scrollHeight;
    try{answer.textContent=await eel.assistant_reply(question)();}catch(error){answer.textContent='Помощник временно недоступен: '+error;}
    messages.scrollTop=messages.scrollHeight;
});
document.getElementById('assistant-question')?.addEventListener('keydown',e=>{if(e.key==='Enter')document.getElementById('assistant-send-btn').click();});
let latestUpdateUrl=null;
async function checkLauncherUpdates(){
    const output=document.getElementById('update-result'),install=document.getElementById('install-update-btn'),button=document.getElementById('check-updates-btn');
    if(!output)return;
    if(button){button.disabled=true;button.textContent='Проверка...';}
    try{
        const result=await eel.check_launcher_updates()();
        latestUpdateUrl=result.download_url||null;
        output.textContent=result.message+(result.version?' ('+result.version+')':'');
        if(result.available&&latestUpdateUrl)install?.classList.remove('hidden');else install?.classList.add('hidden');
    }catch(error){output.textContent='Ошибка проверки: '+error;}
    if(button){button.disabled=false;button.textContent='Проверить обновления сейчас';}
}
document.getElementById('check-updates-btn')?.addEventListener('click',checkLauncherUpdates);
document.getElementById('install-update-btn')?.addEventListener('click',async()=>{
    if(!latestUpdateUrl)return;
    const button=document.getElementById('install-update-btn');button.disabled=true;button.textContent='Загрузка...';
    try{const result=await eel.install_launcher_update(latestUpdateUrl)();document.getElementById('update-result').textContent=result.message||result.error;if(!result.success)button.disabled=false;}
    catch(error){document.getElementById('update-result').textContent='Ошибка: '+error;button.disabled=false;}
});
document.getElementById('auto-update-toggle')?.addEventListener('change',e=>eel.save_settings({auto_update:e.target.checked}));
document.getElementById('save-advanced-settings-btn')?.addEventListener('click',()=>{
    eel.save_settings({
        fullscreen:document.getElementById('fullscreen-toggle').checked,
        jvm_args:document.getElementById('jvm-args-input').value.trim()
    });
    alert('Дополнительные настройки сохранены.');
});

// ====== MODS SCREEN ======
let allMods = [];

async function loadMods() {
    const list = document.getElementById('mods-list');
    if (!list) return;
    list.innerHTML = '<div class="status-msg">Загрузка модов...</div>';
    try {
        allMods = await eel.get_mods_list(modpackName)();
        renderMods(allMods);
    } catch(e) {
        list.innerHTML = '<div class="status-msg" style="color:#ef4444;">Ошибка загрузки</div>';
    }
}

function renderMods(mods) {
    const list = document.getElementById('mods-list');
    const searchInput = document.getElementById('mods-search-input');
    const query = (searchInput?.value || '').toLowerCase();
    const filtered = mods.filter(m => m.name.toLowerCase().includes(query) || m.filename.toLowerCase().includes(query));

    if (filtered.length === 0) {
        list.innerHTML = '<div class="status-msg">Моды не найдены</div>';
        return;
    }

    list.innerHTML = '';
    filtered.forEach(mod => {
        const item = document.createElement('div');
        item.className = 'mod-item';
        item.innerHTML = `
            <div class="mod-icon">
                <svg viewBox="0 0 24 24" width="18" height="18"><path fill="currentColor" d="M20.5 11H19V7c0-1.1-.9-2-2-2h-4V3.5C13 2.12 11.88 1 10.5 1S8 2.12 8 3.5V5H4c-1.1 0-1.99.9-1.99 2v3.8H3.5c1.49 0 2.7 1.21 2.7 2.7s-1.21 2.7-2.7 2.7H2V20c0 1.1.9 2 2 2h3.8v-1.5c0-1.49 1.21-2.7 2.7-2.7s2.7 1.21 2.7 2.7V22H17c1.1 0 2-.9 2-2v-4h1.5c1.38 0 2.5-1.12 2.5-2.5S21.88 11 20.5 11z"/></svg>
            </div>
            <div class="mod-info">
                <div class="mod-name">${mod.name}</div>
                <div class="mod-filename">${mod.filename}</div>
            </div>
            ${mod.is_user_mod ? '<span class="mod-badge-user">МОЙ МОД</span>' : ''}
            ${mod.is_user_mod ? `<button class="mod-delete-btn" data-filename="${mod.filename}" title="Удалить">
                <svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M19,4H15.5L14.5,3H9.5L8.5,4H5V6H19M6,19A2,2 0 0,0 8,21H16A2,2 0 0,0 18,19V7H6V19Z"/></svg>
            </button>` : ''}
        `;

        if (mod.is_user_mod) {
            const delBtn = item.querySelector('.mod-delete-btn');
            delBtn.addEventListener('click', async () => {
                delBtn.innerHTML = '...'; delBtn.style.pointerEvents = 'none';
                const res = await eel.delete_user_mod(mod.filename, modpackName)();
                if (res.success) {
                    item.style.opacity = '0'; item.style.transform = 'translateX(20px)';
                    setTimeout(() => { item.remove(); add_log(`Мод удалён: ${mod.filename}`); }, 300);
                } else {
                    delBtn.innerHTML = '✕'; delBtn.style.pointerEvents = '';
                    add_log(`Ошибка: ${res.error}`);
                }
            });
        }
        list.appendChild(item);
    });
}

// Поиск по модам
document.getElementById('mods-search-input')?.addEventListener('input', () => renderMods(allMods));

// Добавить мод
document.getElementById('add-mod-btn')?.addEventListener('click', async () => {
    const path = await eel.pick_jar_file(modpackName)();
    if (!path) return;
    const btn = document.getElementById('add-mod-btn');
    btn.textContent = 'Копирование...'; btn.style.opacity = '0.6';
    const res = await eel.add_user_mod(path, modpackName)();
    btn.textContent = '+ Добавить мод'; btn.style.opacity = '1';
    if (res.success) {
        add_log(`Мод добавлен: ${res.filename} для Minecraft ${res.minecraft_version || 'выбранного профиля'}`);
        await loadMods();
    } else {
        add_log(`Ошибка: ${res.error}`);
    }
});

// Special installer: always routes XDvisuals to the Minecraft 1.21.4 Fabric profile.
const installXdVisualsButton = document.getElementById('install-xdvisuals-btn');
if (installXdVisualsButton) {
    installXdVisualsButton.addEventListener('click', async () => {
        const targetProfile = 'Minecraft 1.21.4 (Fabric)';
        const sourcePath = await eel.pick_jar_file(targetProfile)();
        if (!sourcePath) return;
        installXdVisualsButton.disabled = true;
        installXdVisualsButton.textContent = 'Установка...';
        const result = await eel.install_xdvisuals(sourcePath)();
        installXdVisualsButton.disabled = false;
        installXdVisualsButton.textContent = 'XDvisuals • 1.21.4';
        if (result?.success) {
            const option = Array.from(document.querySelectorAll('#custom-version-options .custom-option'))
                .find(item => item.dataset.value === targetProfile);
            if (option) option.click();
            else {
                modpackName = targetProfile;
                eel.save_settings({ selected_version: targetProfile });
            }
            add_log('XDvisuals установлен в профиль Minecraft 1.21.4.');
            await loadMods();
            alert('XDvisuals добавлен в профиль Minecraft 1.21.4 (Fabric).');
        } else {
            alert(result?.error || 'Не удалось установить XDvisuals.');
            add_log('Ошибка установки XDvisuals: ' + (result?.error || 'неизвестная ошибка'));
        }
    });
}

// Загружаем моды при переходе на вкладку
navBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        if (btn.getAttribute('data-target') === 'mods-screen') {
            loadMods();
        }
    });
});

// Server monitoring: HolyWorld public events + official FunTime pages.
async function loadHolyWorldEvents() {
    const list = document.getElementById('holyworld-events-list');
    const status = document.getElementById('holyworld-status');
    const count = document.getElementById('holyworld-event-count');
    const minesNote = document.getElementById('holyworld-mines-note');
    if (!list) return;

    list.innerHTML = '<div class="status-msg">Синхронизация с HolyWorld...</div>';
    if (status) status.textContent = 'Обновление';
    try {
        const result = await eel.get_holyworld_events()();
        if (!result || !result.success) {
            throw new Error(result?.error || 'Источник пока недоступен');
        }
        const events = Array.isArray(result.events) ? result.events : [];
        const servers = result.servers || {};
        if (count) count.textContent = String(events.length);
        if (status) status.textContent = 'Подключено';
        if (minesNote && result.mines_note) minesNote.textContent = result.mines_note;
        list.innerHTML = '';

        if (!events.length) {
            list.innerHTML = '<div class="friend-empty">Сейчас API не вернул активных событий.</div>';
            return;
        }

        const pick = (obj, keys) => {
            for (const key of keys) {
                const value = obj && obj[key];
                if (value !== undefined && value !== null && value !== '') {
                    return typeof value === 'object' ? JSON.stringify(value) : String(value);
                }
            }
            return '';
        };

        events.forEach(event => {
            const item = typeof event === 'string' ? { name: event } : (event || {});
            const title = pick(item, ['name', 'title', 'event', 'type', 'id']) || 'Игровое событие';
            const serverId = pick(item, ['server', 'server_id', 'serverId', 'server_name', 'serverName']);
            const serverName = servers[serverId] || serverId;
            const statusText = pick(item, ['status', 'phase', 'state', 'time_left', 'timeSecondsLeft']);
            const loot = pick(item, ['loot', 'reward', 'rarity']);
            const coordinates = pick(item, ['coordinates', 'coords', 'position']);
            const card = document.createElement('div');
            card.className = 'server-event';
            const heading = document.createElement('div');
            heading.className = 'server-event-title';
            heading.textContent = title;
            const meta = document.createElement('div');
            meta.className = 'server-event-meta';
            const details = [];
            if (serverName) details.push('Сервер: ' + serverName);
            if (statusText) details.push('Статус: ' + statusText);
            if (loot) details.push('Награда: ' + loot);
            if (coordinates) details.push('Координаты: ' + coordinates);
            meta.textContent = details.join(' • ') || 'Детали события доступны в API';
            card.append(heading, meta);
            list.appendChild(card);
        });
    } catch (error) {
        if (status) status.textContent = 'Нет связи';
        if (count) count.textContent = '—';
        list.innerHTML = '';
        const msg = document.createElement('div');
        msg.className = 'friend-empty';
        msg.textContent = 'Не удалось получить события: ' + (error?.message || error);
        list.appendChild(msg);
    }
}

function setFunTimeView(view) {
    const eventsFrame = document.getElementById('funtime-events-frame');
    const minesFrame = document.getElementById('funtime-mines-frame');
    document.querySelectorAll('[data-funtime-view]').forEach(button => {
        button.classList.toggle('active', button.dataset.funtimeView === view);
    });
    if (eventsFrame) eventsFrame.classList.toggle('hidden', view !== 'events');
    if (minesFrame) minesFrame.classList.toggle('hidden', view !== 'mines');
}

document.querySelectorAll('[data-funtime-view]').forEach(button => {
    button.addEventListener('click', () => setFunTimeView(button.dataset.funtimeView));
});

const refreshServerButton = document.getElementById('refresh-server-data');
if (refreshServerButton) {
    refreshServerButton.addEventListener('click', async () => {
        refreshServerButton.disabled = true;
        refreshServerButton.textContent = 'Обновление...';
        await loadHolyWorldEvents();
        const activeView = document.querySelector('[data-funtime-view].active')?.dataset.funtimeView || 'mines';
        const frame = document.getElementById(activeView === 'events' ? 'funtime-events-frame' : 'funtime-mines-frame');
        if (frame && frame.dataset.url) frame.src = frame.dataset.url + '?xd_refresh=' + Date.now();
        refreshServerButton.disabled = false;
        refreshServerButton.textContent = '↻ Обновить данные';
    });
}

// XD Cloud account controls. Minecraft authentication remains separate.
const xdEmailInput = document.getElementById('xd-email-input');
const xdPasswordInput = document.getElementById('xd-password-input');
const xdUsernameInput = document.getElementById('xd-username-input');
const xdAccountStatus = document.getElementById('xd-account-status');
const xdLogoutButton = document.getElementById('xd-logout-btn');
function setXdAccountStatus(message, loggedIn=false) {
    if (xdAccountStatus) xdAccountStatus.textContent = message;
    if (xdLogoutButton) xdLogoutButton.classList.toggle('hidden', !loggedIn);
}
async function refreshXdAccountStatus() {
    try {
        const result = await eel.xd_social_status()();
        if (result?.logged_in) {
            setXdAccountStatus('Вошёл как ' + (result.username || result.email || 'XD-пользователь') + '. Синхронизация друзей включена.', true);
            return true;
        }
        setXdAccountStatus('Войди или зарегистрируй XD-аккаунт. Minecraft-аккаунт Ely.by/офлайн остаётся отдельным.', false);
        return false;
    } catch (error) {
        setXdAccountStatus('Не удалось проверить XD-аккаунт: ' + (error?.message || error), false);
        return false;
    }
}
document.getElementById('xd-register-btn')?.addEventListener('click', async () => {
    const email = xdEmailInput?.value.trim();
    const password = xdPasswordInput?.value || '';
    const username = xdUsernameInput?.value.trim();
    if (!email || !password || !username) { alert('Заполни ник XD, email и пароль.'); return; }
    const button = document.getElementById('xd-register-btn');
    button.disabled = true;
    const result = await eel.xd_social_register(email, password, username)();
    button.disabled = false;
    if (result?.success) {
        if (result.confirmation_required) {
            setXdAccountStatus(result.message || 'Проверь email и подтверди регистрацию.');
            alert(result.message || 'Проверь email для подтверждения регистрации.');
        } else {
            setXdAccountStatus('XD-аккаунт создан: ' + result.username, true);
            await loadFriends();
        }
    } else alert(result?.error || 'Не удалось создать XD-аккаунт.');
});
document.getElementById('xd-login-btn')?.addEventListener('click', async () => {
    const email = xdEmailInput?.value.trim();
    const password = xdPasswordInput?.value || '';
    if (!email || !password) { alert('Введи email и пароль XD-аккаунта.'); return; }
    const button = document.getElementById('xd-login-btn');
    button.disabled = true;
    const result = await eel.xd_social_login(email, password)();
    button.disabled = false;
    if (result?.success) {
        setXdAccountStatus('Вошёл как ' + (result.username || email) + '. Синхронизация включена.', true);
        await loadFriends();
    } else alert(result?.error || 'Не удалось войти.');
});
xdLogoutButton?.addEventListener('click', async () => {
    await eel.xd_social_logout()();
    setXdAccountStatus('Выход выполнен. Для синхронизации войди снова.', false);
    await loadFriends();
});

async function loadFriends() {
    const list = document.getElementById('friends-list');
    const note = document.getElementById('friends-presence-note');
    const count = document.getElementById('friends-count');
    if (!list) return;
    try {
        const result = await eel.get_friends()();
        if (!result || !result.success) throw new Error(result?.error || 'Не удалось загрузить список');
        if (note && result.presence_note) note.textContent = result.presence_note;
        const friends = Array.isArray(result.friends) ? result.friends : [];
        const requests = Array.isArray(result.requests) ? result.requests : [];
        if (count) count.textContent = String(friends.length);
        list.innerHTML = '';
        if (requests.length) {
            const requestHeading = document.createElement('div');
            requestHeading.className = 'friend-section-title';
            requestHeading.textContent = 'Входящие запросы';
            list.appendChild(requestHeading);
            requests.forEach(request => {
                const row = document.createElement('div');
                row.className = 'friend-row';
                const details = document.createElement('div');
                details.className = 'friend-details';
                const name = document.createElement('div');
                name.className = 'friend-name';
                name.textContent = request.username || 'Игрок';
                const state = document.createElement('div');
                state.className = 'friend-status';
                state.textContent = 'Хочет добавить тебя в друзья';
                details.append(name, state);
                const accept = document.createElement('button');
                accept.className = 'primary-btn';
                accept.textContent = 'Принять';
                accept.addEventListener('click', async () => {
                    accept.disabled = true;
                    const accepted = await eel.accept_friend_request(request.id)();
                    if (accepted?.success) await loadFriends();
                    else { accept.disabled = false; alert(accepted?.error || 'Не удалось принять запрос'); }
                });
                row.append(details, accept);
                list.appendChild(row);
            });
        }
        if (!friends.length && !requests.length) {
            list.innerHTML = '<div class="friend-empty">Пока нет друзей и входящих запросов. Добавь ник XD-аккаунта друга.</div>';
            return;
        }
        friends.forEach(friend => {
            const username = typeof friend === 'string' ? friend : friend.username;
            const row = document.createElement('div');
            row.className = 'friend-row';
            const avatar = document.createElement('div');
            avatar.className = 'friend-avatar';
            avatar.textContent = (username || '?').slice(0, 1).toUpperCase();
            const details = document.createElement('div');
            details.className = 'friend-details';
            const name = document.createElement('div');
            name.className = 'friend-name';
            name.textContent = username || 'Игрок';
            const state = document.createElement('div');
            state.className = 'friend-status';
            if (friend.online) {
                const parts = ['В сети'];
                if (friend.server) parts.push(friend.server);
                if (friend.version) parts.push('MC ' + friend.version);
                if (friend.coordinates) parts.push('XYZ ' + [friend.coordinates.x, friend.coordinates.y, friend.coordinates.z].map(v => Math.round(v)).join(' / '));
                state.textContent = parts.join(' • ');
            } else state.textContent = 'Не в сети';
            details.append(name, state);
            const remove = document.createElement('button');
            remove.className = 'friend-remove';
            remove.textContent = 'Удалить';
            remove.addEventListener('click', async () => {
                remove.disabled = true;
                const response = await eel.remove_friend(username)();
                if (response?.success) loadFriends();
                else { remove.disabled = false; alert(response?.error || 'Не удалось удалить друга'); }
            });
            row.append(avatar, details, remove);
            list.appendChild(row);
        });
    } catch (error) {
        list.textContent = 'Ошибка: ' + (error?.message || error);
    }
}

const addFriendButton = document.getElementById('friend-add-btn');
const friendNickInput = document.getElementById('friend-nick-input');
if (addFriendButton && friendNickInput) {
    addFriendButton.addEventListener('click', async () => {
        const username = friendNickInput.value.trim();
        if (!username) return;
        addFriendButton.disabled = true;
        const result = await eel.add_friend(username)();
        addFriendButton.disabled = false;
        if (result?.success) {
            friendNickInput.value = '';
            add_log('Друг добавлен: ' + username);
            await loadFriends();
        } else {
            alert(result?.error || 'Не удалось добавить друга');
        }
    });
    friendNickInput.addEventListener('keydown', event => {
        if (event.key === 'Enter') addFriendButton.click();
    });
}

navBtns.forEach(button => {
    button.addEventListener('click', () => {
        const target = button.dataset.target;
        if (target === 'events-screen') loadHolyWorldEvents();
        if (target === 'friends-screen') loadFriends();
    });
});

setInterval(() => {
    const eventsScreen = document.getElementById('events-screen');
    if (eventsScreen?.classList.contains('active')) loadHolyWorldEvents();
}, 30000);

// 64x64 Minecraft skin texture editor (local PNG import/export)
(() => {
    const canvas = document.getElementById('skin-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, 64, 64);
    let drawing = false;
    let tool = 'pencil';
    const preview3dCanvas = document.getElementById('skin-3d-canvas');
    let skinViewer = null;
    let skinPreviewTimer = null;
    function refresh3DPreview() {
        if (!skinViewer) return;
        clearTimeout(skinPreviewTimer);
        skinPreviewTimer = setTimeout(() => {
            try { skinViewer.loadSkin(canvas.toDataURL('image/png')); } catch (err) { console.warn('3D skin preview update failed:', err); }
        }, 90);
    }
    function init3DPreview() {
        if (!preview3dCanvas || !window.skinview3d) return;
        try {
            skinViewer = new skinview3d.SkinViewer({
                canvas: preview3dCanvas,
                width: 320,
                height: 420,
            });
            skinViewer.background = 0x171b28;
            skinViewer.controls.enableRotate = true;
            skinViewer.controls.enableZoom = true;
            skinViewer.controls.enablePan = false;
            skinViewer.zoom = 0.85;
            refresh3DPreview();
        } catch (err) {
            console.warn('3D skin viewer initialization failed:', err);
            const note = document.createElement('p');
            note.className = 'skin-hint';
            note.textContent = '3D предпросмотр недоступен. Проверь подключение к интернету.';
            preview3dCanvas.replaceWith(note);
        }
    }
    init3DPreview();
    const colorInput = document.getElementById('skin-color');
    const pencilBtn = document.getElementById('skin-pencil');
    const eraserBtn = document.getElementById('skin-eraser');

    function pixelFromEvent(e) {
        const rect = canvas.getBoundingClientRect();
        return {
            x: Math.max(0, Math.min(63, Math.floor((e.clientX - rect.left) / rect.width * 64))),
            y: Math.max(0, Math.min(63, Math.floor((e.clientY - rect.top) / rect.height * 64)))
        };
    }
    function paint(e) {
        const p = pixelFromEvent(e);
        ctx.fillStyle = tool === 'eraser' ? 'rgba(0,0,0,0)' : colorInput.value;
        if (tool === 'eraser') ctx.clearRect(p.x, p.y, 1, 1);
        else ctx.fillRect(p.x, p.y, 1, 1);
        refresh3DPreview();
    }
    canvas.addEventListener('pointerdown', e => { drawing = true; canvas.setPointerCapture(e.pointerId); paint(e); });
    canvas.addEventListener('pointermove', e => { if (drawing) paint(e); });
    canvas.addEventListener('pointerup', () => drawing = false);
    canvas.addEventListener('pointercancel', () => drawing = false);

    function setTool(next) {
        tool = next;
        pencilBtn.classList.toggle('active', tool === 'pencil');
        eraserBtn.classList.toggle('active', tool === 'eraser');
        canvas.style.cursor = tool === 'eraser' ? 'cell' : 'crosshair';
    }
    pencilBtn.addEventListener('click', () => setTool('pencil'));
    eraserBtn.addEventListener('click', () => setTool('eraser'));
    document.getElementById('skin-clear').addEventListener('click', () => {
        if (confirm('Очистить весь холст?')) { ctx.clearRect(0, 0, 64, 64); refresh3DPreview(); }
    });
    document.getElementById('skin-import').addEventListener('change', e => {
        const file = e.target.files && e.target.files[0];
        if (!file) return;
        const img = new Image();
        img.onload = () => {
            if (img.width !== 64 || img.height !== 64) {
                alert('Нужен PNG размером ровно 64×64 пикселя.');
                URL.revokeObjectURL(img.src);
                return;
            }
            ctx.clearRect(0, 0, 64, 64);
            ctx.drawImage(img, 0, 0);
            refresh3DPreview();
            URL.revokeObjectURL(img.src);
            e.target.value = '';
        };
        img.onerror = () => alert('Не удалось открыть изображение.');
        img.src = URL.createObjectURL(file);
    });
    document.getElementById('skin-save-library')?.addEventListener('click', async () => {
        const result = await eel.save_skin_texture(canvas.toDataURL('image/png'))();
        if (result.success) alert('Скин сохранён в библиотеку XDlauncher.');
        else alert(result.error || 'Не удалось сохранить скин.');
    });

    const cosmeticInput = document.getElementById('cosmetic-import');
    const cosmeticsList = document.getElementById('cosmetics-list');
    async function refreshCosmeticsList() {
        if (!cosmeticsList) return;
        const names = await eel.list_cosmetics()();
        cosmeticsList.textContent = names.length
            ? 'Импортировано: ' + names.join(', ')
            : 'Пока нет импортированной косметики.';
    }
    cosmeticInput?.addEventListener('change', event => {
        const file = event.target.files && event.target.files[0];
        if (!file) return;
        if (file.type !== 'image/png') {
            alert('Выбери PNG-файл.');
            event.target.value = '';
            return;
        }
        const reader = new FileReader();
        reader.onload = async () => {
            const result = await eel.import_cosmetic_png(file.name, reader.result)();
            if (!result.success) alert(result.error || 'Не удалось импортировать косметику.');
            else {
                alert(`Текстура ${result.filename} сохранена (${result.width}×${result.height}).`);
                await refreshCosmeticsList();
            }
            event.target.value = '';
        };
        reader.onerror = () => alert('Не удалось прочитать файл.');
        reader.readAsDataURL(file);
    });
    refreshCosmeticsList();

    document.getElementById('skin-export').addEventListener('click', () => {
        const link = document.createElement('a');
        link.download = 'XDlauncher-skin.png';
        link.href = canvas.toDataURL('image/png');
        link.click();
    });
})();

// Restore the XD Cloud account badge after all friends-screen controls are initialized.
refreshXdAccountStatus();

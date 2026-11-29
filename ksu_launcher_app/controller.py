import threading
import os
import sys
import subprocess
from model import LauncherAPI
import eel

launcher = LauncherAPI()

def ensure_desktop_shortcut():
    """Create/update a Desktop shortcut using the icon embedded in this EXE."""
    if not getattr(sys, "frozen", False) or os.name != "nt":
        return
    exe_path = os.path.abspath(sys.executable)
    env = os.environ.copy()
    env["XDLAUNCHER_EXE_PATH"] = exe_path
    script = r"""
$exe = $env:XDLAUNCHER_EXE_PATH
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'XDlauncher.lnk'
$ws = New-Object -ComObject WScript.Shell
$shortcut = $ws.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = Split-Path -Parent $exe
$shortcut.IconLocation = "$exe,0"
$shortcut.Description = 'XDlauncher'
$shortcut.Save()
"""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=15,
            check=False
        )
    except Exception as exc:
        print("Desktop shortcut could not be updated:", exc)

ensure_desktop_shortcut()


@eel.expose
def login(username, password, totp=None):
    return launcher.login(username, password, totp)

@eel.expose
def skip_login():
    return launcher.skip_login()

@eel.expose
def offline_login(username):
    return launcher.offline_login(username)

@eel.expose
def save_skin_texture(data_url):
    return launcher.save_skin_texture(data_url)

@eel.expose
def import_cosmetic_png(filename, data_url):
    return launcher.import_cosmetic_png(filename, data_url)

@eel.expose
def list_cosmetics():
    return launcher.list_cosmetics()

@eel.expose
def get_settings():
    return launcher.load_settings()

@eel.expose
def save_settings(new_settings):
    launcher.save_settings(new_settings)

@eel.expose
def start_launch(version_name):
    def report(text, p):
        eel.update_status(text, p)()
    threading.Thread(target=launcher.download_and_launch, args=(version_name, report), daemon=True).start()

@eel.expose
def update_modpack(version_name):
    def report(text, p):
        eel.update_status(text, p)()
    threading.Thread(target=launcher.download_and_launch, args=(version_name, report, True, True), daemon=True).start()

@eel.expose
def full_update(version_name):
    def report(text, p):
        eel.update_status(text, p)()
    threading.Thread(target=launcher.download_and_launch, args=(version_name, report, True), daemon=True).start()

@eel.expose
def pick_folder():
    return launcher.pick_folder()

@eel.expose
def open_url(url):
    launcher.open_url(url)

@eel.expose
def search_modrinth(query, version, project_type, page):
    return launcher.search_modrinth(query, version, project_type, page)

@eel.expose
def install_modrinth(project_id, version, folder_name):
    return launcher.install_modrinth_project(project_id, version, folder_name)

@eel.expose
def logout():
    return launcher.logout()

@eel.expose
def get_versions_list():
    return launcher.get_versions_list()

@eel.expose
def get_mods_list(version_name):
    return launcher.get_mods_list(version_name)

@eel.expose
def pick_jar_file(version_name):
    return launcher.pick_jar_file(version_name)

@eel.expose
def add_user_mod(src_path, version_name):
    return launcher.add_user_mod(src_path, version_name)

@eel.expose
def delete_user_mod(filename, version_name):
    return launcher.delete_user_mod(filename, version_name)


@eel.expose
def install_xdvisuals(src_path):
    return launcher.install_xdvisuals(src_path)


@eel.expose
def get_holyworld_events():
    return launcher.get_holyworld_events()


@eel.expose
def xd_social_register(email, password, username):
    return launcher.xd_social_register(email, password, username)

@eel.expose
def xd_social_login(email, password):
    return launcher.xd_social_login(email, password)

@eel.expose
def xd_social_status():
    return launcher.xd_social_status()

@eel.expose
def xd_social_logout():
    return launcher.xd_social_logout()

@eel.expose
def accept_friend_request(request_id):
    return launcher.accept_friend_request(request_id)

@eel.expose
def set_xd_coordinate_sharing(enabled):
    return launcher.set_xd_coordinate_sharing(enabled)

@eel.expose
def update_xd_presence(is_online=True, server_name=None, server_address=None, minecraft_version=None,
                       x=None, y=None, z=None, share_coordinates=False):
    return launcher.update_xd_presence(is_online, server_name, server_address, minecraft_version,
                                       x, y, z, share_coordinates)

@eel.expose
def get_friends():
    return launcher.get_friends()

@eel.expose
def add_friend(username):
    return launcher.add_friend(username)

@eel.expose
def remove_friend(username):
    return launcher.remove_friend(username)


@eel.expose
def get_accounts():
    return launcher.get_accounts()

@eel.expose
def switch_account(username):
    return launcher.switch_account(username)

@eel.expose
def install_fabric_api(version_name):
    return launcher.install_fabric_api(version_name)

@eel.expose
def export_modpack(version_name):
    return launcher.export_modpack(version_name)

@eel.expose
def import_modpack(version_name):
    return launcher.import_modpack(version_name)

@eel.expose
def assistant_reply(question):
    return launcher.assistant_reply(question)

@eel.expose
def check_launcher_updates():
    return launcher.check_launcher_updates()

@eel.expose
def install_launcher_update(download_url):
    return launcher.install_launcher_update(download_url)

# @eel.expose
# def on_version_selected(version):
#     return launcher.on_version_selected(version)


# Initialize Eel with the web directory
eel.init(launcher.resource_path('view'))
print("XDlauncher started. Port conflict protection enabled.")
# Robust startup logic to find a suitable browser
# Chrome and Edge are prioritized for standalone window mode.
# Default is the safe fallback.
for browser in ['chrome', 'msedge', 'edge', 'default']:
    try:
        print(f"Starting XDlauncher in {browser} mode...")
        eel.start('index.html', size=(900, 700), port=0, mode=browser)
        # If eel.start returns, the window was closed normally. 
        # We exit the loop and the script.
        break
    except OSError:
        # This occurs ONLY if the browser executable is not found.
        print(f"{browser} not found, trying next option...")
        continue
    except SystemExit:
        # Standard Eel/Bottle closure behavior.
        break
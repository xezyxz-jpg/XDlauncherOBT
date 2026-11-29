import os
import uuid
import hashlib
import base64
import struct
import re
import requests
import json
import shutil
import threading
import zipfile
import subprocess
import sys
import webbrowser
import time
import tkinter as tk
from tkinter import filedialog
import gdown
import minecraft_launcher_lib
from minecraft_launcher_lib._helper import SUBPROCESS_STARTUP_INFO
from minecraft_launcher_lib.vanilla_launcher import do_vanilla_launcher_profiles_exists, \
    create_empty_vanilla_launcher_profiles_file
from nbt import nbt
import csv
import urllib.request
import math
import shlex
import platform

VERSIONS_URL = 'https://docs.google.com/spreadsheets/d/1rW6vIDIhrlXweWmcSU3eNVbSrhQjxs346XdkWJlaNUw/export?format=csv'
AUTHLIB_URL = "https://authserver.ely.by"
ALLOWED_MINECRAFT_VERSIONS = {"1.16.5", "1.21.4", "1.21.11"}
APP_VERSION = os.environ.get("XDLAUNCHER_VERSION", "0.0.0")

# Supabase public client configuration. The publishable key is safe to ship in a client;
# row-level security remains the authorization boundary.
XD_SUPABASE_URL = "https://apyvqiycvdsndsqaeoaq.supabase.co"
XD_SUPABASE_KEY = "sb_publishable__tx-vBuzxZpr4P1TD7Rw2g_uskgjPgq"

class LauncherAPI:
    def __init__(self):
        # Global fix: Always use the root of C: to avoid Cyrillic/Admin issues in AppData
        self.minecraft_dir = "C:\\.xdlauncher"
        # Ensure directories exist
        os.makedirs(self.minecraft_dir, exist_ok=True)
        self.versions_data = []
        self.selected_version = None
        self.current_user = None
        self.USER_MODS_FILE = "user_mods.json"
        # Файлы конфигурации
        self.settings_file = os.path.join(self.minecraft_dir, "ksuserver_settings.json")
        self.versions_file = os.path.join(self.minecraft_dir, "ksuserver_versions.json")
        self.authlib_injector = self.resource_path("authlib-injector-1.2.7.jar")
        self.settings = self.load_settings()
        if not os.path.exists(self.settings_file):
            self.save_settings(self.settings)


    # Сохранение и загрузка конфигурационных файлов лаунчера
    def load_settings(self):
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if "install_method" not in data:
                        data["install_method"] = "official"
                    return data
            except: pass
        return {"path": self.minecraft_dir, "ram": 4096, "install_method": "official"}


    def save_settings(self, new_settings):
        self.settings.update(new_settings)
        with open(self.settings_file, 'w', encoding='utf-8') as f:
            json.dump(self.settings, f, indent=2)


    def load_versions_file(self, file):
        if os.path.exists(file):
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except: pass
        return {}


    def save_versions_file(self, vary, new_value, file):
        with open(file, 'w', encoding='utf-8') as f:
            json.dump(new_value, f, indent=2)


    # Вход через Ely.by или без него
    def login(self, username, password, totp=None):
        auth_pass = f"{password}:{totp}" if totp else password
        payload = {"username": username, "password": auth_pass, "requestUser": True}
        try:
            response = requests.post("https://authserver.ely.by/auth/authenticate", json=payload, timeout=15)
            if response.status_code == 200:
                data = response.json()
                self.current_user = {
                    "username": data["selectedProfile"]["name"],
                    "uuid": data["selectedProfile"]["id"],
                    "access_token": data["accessToken"],
                    "offline": False
                }
                accounts = self.settings.get("accounts", [])
                accounts = [a for a in accounts if a.get("username") != username]
                accounts.append({"username": username, "password": password})
                self.save_settings({"username": username, "password": password, "accounts": accounts, "active_account": username, "auth_type": "ely", "offline_username": ""})
                return {"success": True, "username": self.current_user["username"]}
            else:
                try: err_msg = response.json().get("errorMessage", "Ошибка входа")
                except: err_msg = "Ошибка сервера"
                return {"success": False, "error": err_msg}
        except Exception as e:
            return {"success": False, "error": str(e)}


    def logout(self):
        self.save_settings({"username": "", "password": "", "offline_username": "", "auth_type": ""})
        self.current_user = None
        return True

    def offline_login(self, username):
        """Start Minecraft with a deterministic vanilla OfflinePlayer UUID."""
        username = str(username or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", username):
            return {"success": False, "error": "Ник должен содержать 3–16 символов: латинские буквы, цифры или _."}
        digest = hashlib.md5(("OfflinePlayer:" + username).encode("utf-8")).digest()
        offline_uuid = str(uuid.UUID(bytes=digest, version=3))
        self.current_user = {
            "username": username,
            "uuid": offline_uuid,
            "access_token": "",
            "offline": True
        }
        self.save_settings({
            "username": "",
            "password": "",
            "offline_username": username,
            "auth_type": "offline"
        })
        return {"success": True, "username": username, "mode": "offline"}


    def get_accounts(self):
        return [{"username": a.get("username", "")} for a in self.settings.get("accounts", []) if a.get("username")]

    def switch_account(self, username):
        account = next((a for a in self.settings.get("accounts", []) if a.get("username") == username), None)
        if not account:
            return {"success": False, "error": "Аккаунт не найден"}
        return self.login(username, account.get("password", ""))

    def install_fabric_api(self, version_name):
        try:
            info = next((v for v in self.versions_data if v.get("name") == version_name), None)
            if not info:
                return {"success": False, "error": "Сначала выберите версию Minecraft"}
            mc_version = info["minecraft_version"]
            game_dir = os.path.join(os.path.abspath(self.settings.get("path", self.minecraft_dir)), info["name"])
            mods_dir = os.path.join(game_dir, "mods")
            os.makedirs(mods_dir, exist_ok=True)
            response = requests.get("https://api.modrinth.com/v2/project/P7dR8mSH/version", params={"game_versions": json.dumps([mc_version]), "loaders": json.dumps(["fabric"])}, headers={"User-Agent": "XDlauncher/1.0"}, timeout=20)
            response.raise_for_status()
            builds = response.json()
            if not builds:
                return {"success": False, "error": f"Fabric API пока не опубликован для Minecraft {mc_version}"}
            files = builds[0].get("files", [])
            file_info = next((f for f in files if f.get("primary")), files[0] if files else None)
            if not file_info:
                return {"success": False, "error": "Modrinth не вернул файл Fabric API"}
            download = requests.get(file_info["url"], timeout=45)
            download.raise_for_status()
            with open(os.path.join(mods_dir, file_info["filename"]), "wb") as stream:
                stream.write(download.content)
            return {"success": True, "filename": file_info["filename"], "version": mc_version}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def export_modpack(self, version_name):
        try:
            info = next((v for v in self.versions_data if v.get("name") == version_name), None)
            if not info:
                return {"success": False, "error": "Версия не выбрана"}
            game_dir = os.path.join(os.path.abspath(self.settings.get("path", self.minecraft_dir)), info["name"])
            root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
            target = filedialog.asksaveasfilename(defaultextension=".zip", filetypes=[("XD modpack", "*.zip")], initialfile=f"XD-modpack-{info['minecraft_version']}.zip")
            root.destroy()
            if not target:
                return {"success": False, "error": "Отменено"}
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("xdlauncher-modpack.json", json.dumps({"name": "XDlauncher modpack", "minecraft": info["minecraft_version"], "loader": "Fabric"}, ensure_ascii=False, indent=2))
                for folder in ("mods", "config", "resourcepacks", "shaderpacks"):
                    source = os.path.join(game_dir, folder)
                    if os.path.isdir(source):
                        for base, _, files in os.walk(source):
                            for filename in files:
                                full = os.path.join(base, filename)
                                archive.write(full, os.path.relpath(full, game_dir))
            return {"success": True, "path": target}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def import_modpack(self, version_name):
        try:
            info = next((v for v in self.versions_data if v.get("name") == version_name), None)
            if not info:
                return {"success": False, "error": "Сначала выберите версию"}
            root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
            source = filedialog.askopenfilename(filetypes=[("ZIP archive", "*.zip")])
            root.destroy()
            if not source:
                return {"success": False, "error": "Отменено"}
            game_dir = os.path.join(os.path.abspath(self.settings.get("path", self.minecraft_dir)), info["name"])
            os.makedirs(game_dir, exist_ok=True)
            with zipfile.ZipFile(source, "r") as archive:
                allowed = ("mods/", "config/", "resourcepacks/", "shaderpacks/", "xdlauncher-modpack.json")
                for member in archive.infolist():
                    name = member.filename.replace("\\", "/")
                    if name.startswith("/") or ".." in name.split("/") or not name.startswith(allowed):
                        continue
                    archive.extract(member, game_dir)
            return {"success": True, "filename": os.path.basename(source)}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def assistant_reply(self, question):
        q = (question or "").strip().lower()
        if not q:
            return "Напиши вопрос о запуске, Fabric, модах, аккаунте или настройках."
        if any(w in q for w in ("fabric api", "фабрик апи")):
            return "Выбери нужную версию Minecraft и нажми «Установить Fabric API». Файл будет скачан в папку mods выбранной сборки."
        if any(w in q for w in ("краш", "ошибка", "вылет")):
            return "Проверь совместимость модов с выбранной версией Minecraft и Fabric. Убери недавно добавленные моды, проверь RAM и попробуй запустить игру снова."
        if any(w in q for w in ("модпак", "сборк")):
            return "В блоке «Сборки модов» можно экспортировать или импортировать ZIP с папками mods, config, resourcepacks и shaderpacks."
        if any(w in q for w in ("аккаунт", "войти", "смен")):
            return "Добавь аккаунт через Ely.by, затем выбери его в списке сохранённых аккаунтов и нажми «Переключить»."
        if any(w in q for w in ("обнов", "верси")):
            return "Проверка обновлений доступна в настройках. Она получает последний опубликованный GitHub Release проекта."
        return "Я встроенный помощник XDlauncher. Пока подсказываю по запуску Minecraft, Fabric, модам, сборкам, аккаунтам и настройкам. Для ответов на любые вопросы потребуется подключить облачную ИИ-модель."

    def check_launcher_updates(self):
        try:
            response = requests.get("https://api.github.com/repos/xezyxz-jpg/XDlauncherOBT/releases/latest", headers={"Accept": "application/vnd.github+json"}, timeout=12)
            if response.status_code == 404:
                return {"success": True, "available": False, "current_version": APP_VERSION, "message": "Релизов пока нет. Автообновление станет доступно после публикации первого GitHub Release."}
            response.raise_for_status()
            release = response.json()
            tag = release.get("tag_name", "latest")
            def version_key(value):
                try:
                    return tuple(int(part) for part in str(value).lower().lstrip("v").split("."))
                except ValueError:
                    return ()
            newer = bool(version_key(tag) and version_key(tag) > version_key(APP_VERSION))
            asset = next((a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".exe")), None)
            available = newer and bool(asset)
            return {"success": True, "available": available, "version": tag, "current_version": APP_VERSION, "notes": release.get("body", ""), "download_url": asset.get("browser_download_url") if available else None, "message": "Найдена новая версия" if available else ("Лаунчер обновлён" if not newer else "В релизе нет EXE-файла")}
        except Exception as exc:
            return {"success": False, "available": False, "current_version": APP_VERSION, "message": str(exc)}

    def install_launcher_update(self, download_url):
        try:
            if not getattr(sys, "frozen", False) or platform.system() != "Windows":
                return {"success": False, "error": "Автоустановка доступна в собранной Windows-версии лаунчера"}
            if not str(download_url).startswith("https://github.com/"):
                return {"success": False, "error": "Недопустимый адрес обновления"}
            response = requests.get(download_url, stream=True, timeout=60)
            response.raise_for_status()
            current_exe = os.path.abspath(sys.executable)
            new_exe = current_exe + ".update"
            with open(new_exe, "wb") as output:
                for chunk in response.iter_content(1024 * 1024):
                    if chunk:
                        output.write(chunk)
            script = current_exe + ".update.bat"
            with open(script, "w", encoding="utf-8") as bat:
                bat.write('@echo off\r\ntimeout /t 2 /nobreak >nul\r\n')
                bat.write(f'taskkill /PID {os.getpid()} /F >nul 2>&1\r\n')
                bat.write('timeout /t 1 /nobreak >nul\r\n')
                bat.write(f'copy /Y "{new_exe}" "{current_exe}" >nul\r\n')
                bat.write(f'start "" "{current_exe}"\r\n')
                bat.write(f'del "{new_exe}"\r\ndel "%~f0"\r\n')
            subprocess.Popen(["cmd", "/c", script], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return {"success": True, "message": "Обновление загружено. Лаунчер перезапустится."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def skip_login(self):
        return self.offline_login(self.settings.get("offline_username") or "Player")


    # Загрузка модпаков и модлоадеров
    def _download_modpack(self, info, game_dir, report_callback):
        if not info['id_archive']:
            return
        mods_dir = os.path.join(game_dir, "mods")
        output = os.path.join(game_dir, "archive.zip")
        report_callback("Загрузка модов...", 60)
        gdown.download(id=info['id_archive'], output=output, quiet=True)
        if os.path.exists(output):
            report_callback("Распаковка...", 75)
            if os.path.exists(mods_dir):
                shutil.rmtree(mods_dir)
            with zipfile.ZipFile(output, 'r') as zip_ref:
                zip_ref.extractall(game_dir)
            os.remove(output)


    # def _download_modloader(self, info, game_dir, report_callback):
    #     path_text = game_dir
    #     output = os.path.join(path_text, "archive1.zip")
    #     report_callback("Загрузка модлоадера...", 40)
    #     gdown.download(id=info['modloader-id'], output=output, quiet=True)
    #     if os.path.exists(output):
    #         report_callback("Распаковка...", 50)
    #         with zipfile.ZipFile(output, 'r') as zip_ref:
    #             zip_ref.extractall(path_text)
    #         os.remove(output)


    def mirror_install_neoforge(self, target_directory, report_callback, fat_installer_id, java, callback=None):
        cb = callback if callback else {"setStatus": lambda x: None, "setProgress": lambda x: None, "setMax": lambda x: None}

        if not do_vanilla_launcher_profiles_exists(target_directory):
            create_empty_vanilla_launcher_profiles_file(target_directory)

        installer_path = os.path.join(target_directory, "fat-installer.jar")

        report_callback("Загрузка загрузчика (Зеркало)...", 45)
        gdown.download(id=fat_installer_id, output=installer_path, quiet=True)

        if os.path.exists(installer_path):
            report_callback("Установка загрузчика (Зеркало)...", 55)
            if "setStatus" in cb: cb["setStatus"]("Running fat installer")

            subprocess.run(
                [java, "-jar", installer_path, "--install-client", target_directory],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=target_directory,
                check=True,
                startupinfo=SUBPROCESS_STARTUP_INFO
            )

            os.remove(installer_path)
        else:
            report_callback("Зеркало не работает.", 55)
            raise Exception("Не удалось скачать установщик с Google Drive")


    def mirror_install_forge(self, target_directory, report_callback, fat_installer_id, java, info, callback=None):
        cb = callback if callback else {"setStatus": lambda x: None, "setProgress": lambda x: None, "setMax": lambda x: None}

        if not do_vanilla_launcher_profiles_exists(target_directory):
            create_empty_vanilla_launcher_profiles_file(target_directory)

        installer_path = os.path.join(target_directory, "fat-installer.jar")
        output = os.path.join(target_directory, "modloader.zip")

        report_callback("Загрузка загрузчика (Зеркало)...", 45)
        gdown.download(id=fat_installer_id, output=output, quiet=True)

        if os.path.exists(output):
            report_callback("Установка загрузчика (Зеркало)...", 55)
            if "setStatus" in cb: cb["setStatus"]("Running fat installer")

            with zipfile.ZipFile(output, 'r') as zip_ref:
                zip_ref.extractall(target_directory)

            subprocess.run(
                [java, "-jar", installer_path, "--installClient", target_directory],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=target_directory,
                check=True,
                startupinfo=SUBPROCESS_STARTUP_INFO
            )

            # Создание natives папки
            version_folder = os.path.join(target_directory, "versions", str(info['minecraft_version']+"-"+info['modloader']+"-"+info['modloader_version']))
            minecraft_launcher_lib.natives.extract_natives(info['minecraft_version'], target_directory, os.path.join(version_folder, "natives"))

            # Перемещение client.jar
            filename_client_jar = str(info['minecraft_version']+"-"+info['modloader']+"-"+info['modloader_version']+".jar")
            shutil.move(os.path.join(target_directory, filename_client_jar), os.path.join(version_folder, filename_client_jar))

            os.remove(installer_path)
            os.remove(output)
        else:
            report_callback("Зеркало не работает.", 55)
            raise Exception("Не удалось скачать установщик с Google Drive")


    # Основной метод установки и запуска. Поддерживает быстрый запуск
    def download_and_launch(self, version_name, report_callback, force_update=False, only_modpack=False):
        """Install the selected Minecraft version and then launch it."""
        try:
            info = next(
                (v for v in self.versions_data if version_name == v.get('name')),
                None
            )
            if not info:
                report_callback("Ошибка: версия не найдена. Обновите список версий.", 0)
                return

            mc_version = info['minecraft_version']
            game_dir = os.path.join(
                os.path.abspath(self.settings.get("path", self.minecraft_dir)),
                info['name']
            )
            os.makedirs(game_dir, exist_ok=True)
            version_path = os.path.join(game_dir, "versions", mc_version)

            if only_modpack:
                report_callback("Для обычных версий Minecraft обновление модпака не требуется.", 0)
                return

            if force_update and os.path.isdir(version_path):
                shutil.rmtree(version_path)

            report_callback(f"Проверка и скачивание Minecraft {mc_version}...", 5)
            progress_state = {"current": 0.0, "maximum": 100.0, "status": "Подготовка загрузки..."}

            def set_status(value):
                progress_state["status"] = str(value)
                report_callback(progress_state["status"], 5 + int(
                    80 * progress_state["current"] / max(progress_state["maximum"], 1)
                ))

            def set_max(value):
                try:
                    progress_state["maximum"] = max(float(value), 1.0)
                except (TypeError, ValueError):
                    progress_state["maximum"] = 100.0

            def set_progress(value):
                try:
                    progress_state["current"] = float(value)
                    percent = 5 + int(
                        80 * progress_state["current"] / max(progress_state["maximum"], 1)
                    )
                    report_callback(progress_state["status"], min(percent, 85))
                except (TypeError, ValueError):
                    report_callback(f"Скачивание Minecraft {mc_version}...", 10)

            callback = {
                "setStatus": set_status,
                "setProgress": set_progress,
                "setMax": set_max
            }

            # Reuse an already installed Fabric profile. Calling Fabric's installer
            # on every launch can re-run asset/library resolution and cause needless
            # downloads. The profile lives inside this version's stable game_dir.
            versions_dir = os.path.join(game_dir, "versions")
            fabric_version_id = None
            if os.path.isdir(versions_dir) and not force_update:
                candidates = []
                for entry in os.listdir(versions_dir):
                    if not entry.startswith("fabric-loader-"):
                        continue
                    profile_json = os.path.join(versions_dir, entry, f"{entry}.json")
                    if not os.path.isfile(profile_json):
                        continue
                    try:
                        with open(profile_json, "r", encoding="utf-8") as profile_file:
                            profile_data = json.load(profile_file)
                        if profile_data.get("inheritsFrom") == mc_version:
                            candidates.append(entry)
                    except (OSError, ValueError):
                        continue
                if candidates:
                    # Prefer the newest-named installed Fabric profile deterministically.
                    fabric_version_id = sorted(candidates)[-1]

            if fabric_version_id is None:
                report_callback(f"Установка Fabric для Minecraft {mc_version}...", 10)
                fabric_loader = minecraft_launcher_lib.mod_loader.get_mod_loader("fabric")
                fabric_version_id = fabric_loader.install(
                    mc_version, game_dir, callback=callback
                )
            else:
                report_callback(
                    f"Fabric для Minecraft {mc_version} уже установлен. Используем кэш...",
                    85
                )

            fabric_profile = os.path.join(
                game_dir, "versions", fabric_version_id, f"{fabric_version_id}.json"
            )
            if not os.path.isfile(fabric_profile):
                raise FileNotFoundError(
                    f"Не найден профиль Fabric: {fabric_profile}. Попробуйте установить ещё раз."
                )

            report_callback(
                f"Fabric для Minecraft {mc_version} установлен. Подготовка запуска...", 90
            )

            is_offline = bool(self.current_user and self.current_user.get("offline"))
            options = {
                "username": self.current_user["username"] if self.current_user else "Player",
                "uuid": self.current_user["uuid"] if self.current_user else str(uuid.uuid4()),
                "token": self.current_user["access_token"] if self.current_user and not is_offline else "0",
                "gameDirectory": game_dir,
                "jvmArguments": (
                    [
                        f"-javaagent:{self.authlib_injector}={AUTHLIB_URL}",
                        "-Dauthlibinjector.noLogFile",
                        f"-Xmx{self.settings.get('ram', 4096)}M"
                    ] if self.current_user and not is_offline else [f"-Xmx{self.settings.get('ram', 4096)}M"]
                )
            }
            extra_jvm_args = self.settings.get("jvm_args", "").strip()
            if extra_jvm_args:
                options["jvmArguments"].extend(shlex.split(extra_jvm_args))
            if self.settings.get("fullscreen"):
                options["fullscreen"] = True
            cmd = minecraft_launcher_lib.command.get_minecraft_command(
                fabric_version_id, game_dir, options
            )
            report_callback(f"Запуск Minecraft {mc_version} с Fabric...", 95)
            proc = subprocess.Popen(
                cmd,
                cwd=game_dir,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            def monitor_xd_presence():
                if not self.xd_social_status().get("logged_in"):
                    return
                share = bool(self.settings.get("share_coordinates", False))
                try:
                    self.update_xd_presence(True, minecraft_version=mc_version, share_coordinates=share)
                    while proc.poll() is None:
                        time.sleep(45)
                        share = bool(self.settings.get("share_coordinates", False))
                        self.update_xd_presence(True, minecraft_version=mc_version, share_coordinates=share)
                finally:
                    self.update_xd_presence(False)
            threading.Thread(target=monitor_xd_presence, daemon=True).start()
            threading.Thread(target=lambda: proc.wait(), daemon=True).start()
            report_callback(f"Minecraft {mc_version} с Fabric запущен.", 100)
        except Exception as e:
            report_callback(f"Ошибка установки/запуска: {e}", 0)


    # Выбор папки с игрой
    def pick_folder(self):
        root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
        path = filedialog.askdirectory(initialdir=self.minecraft_dir)
        root.destroy()
        return path.replace("/", "\\") if path else None


    def open_url(self, url):
        webbrowser.open(url)


    def search_modrinth(self, query, version_name, project_type, page=1, limit=12):
        try:
            info = {}
            for v in self.versions_data:
                if version_name == v.get('name'):
                    info = v; break
            version = info['minecraft_version']
            offset = (page - 1) * limit
            # Optimized version check
            search_version = version
            if version.count('.') > 1:
                search_version = '.'.join(version.split('.')[:2])
            headers = {"User-Agent": "XDlauncher/0.1.2"}
            # project_type can be 'resourcepack' or 'shader'
            base_url = "https://api.modrinth.com/v2/search"
            facets = f'[["project_type:{project_type}"],["versions:{version}"]]'
            url = f"{base_url}?query={query}&facets={facets}&offset={offset}&limit={limit}&index=downloads"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code != 200:
                return {"hits": [], "total_hits": 0, "error": f"Ошибка Modrinth: {res.status_code}"}
            data = res.json()
            # Final fallback: try base version if 0 results
            if data.get('total_hits', 0) == 0 and search_version != version:
                facets_base = f'[["project_type:{project_type}"],["versions:{search_version}"]]'
                url_base = f"{base_url}?query={query}&facets={facets_base}&offset={offset}&limit={limit}&index=downloads"
                res = requests.get(url_base, headers=headers, timeout=10)
                data = res.json()
            return data
        except Exception as e:
            return {"hits": [], "total_hits": 0, "error": f"сбой сети"}


    def install_modrinth_project(self, project_id, version_name, folder_name):
        try:
            info = {}
            for v in self.versions_data:
                if version_name == v.get('name'):
                    info = v; break
            version = info['minecraft_version']
            headers = {"User-Agent": "XDlauncher/0.1.2"}
            # Find compatible versions
            url = f"https://api.modrinth.com/v2/project/{project_id}/version?game_versions=[\"{version}\"]"
            res = requests.get(url, headers=headers, timeout=10)
            versions = res.json()
            if not versions:
                return {"success": False, "error": "Нет совместимых версий"}
            lat = versions[0]
            file_info = next((f for f in lat['files'] if f['primary']), lat['files'][0])
            dl_url = file_info['url']
            fname = file_info['filename']
            # Target folder (resourcepacks or shaderpacks)
            game_dir = self.settings.get("path", self.minecraft_dir)+"\\"+info['name']
            target_dir = os.path.join(game_dir, folder_name)
            os.makedirs(target_dir, exist_ok=True)
            # Download
            dest = os.path.join(str(target_dir), fname)
            r = requests.get(dl_url, stream=True, timeout=15)
            with open(dest, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
            return {"success": True, "filename": fname}
        except Exception as e:
            return {"success": False, "error": str(e)}


    # Фича добавления сервера в servers.dat
    def add_server_to_list(self, minecraft_dir: str, server_name: str, server_ip: str):
        try:
            servers_dat = os.path.join(minecraft_dir, "servers.dat")
            # Читаем существующий файл или создаем новый
            if os.path.exists(servers_dat):
                with open(servers_dat, "rb") as f:
                    data = nbt.NBTFile(buffer=f)
                servers_list = data["servers"]
                # Проверяем, не добавлен ли уже такой сервер
                for server in servers_list.tags:
                    if server["ip"].value == server_ip:
                        print(f"{server_name} (IP: {server_ip}) already in list")
                        return True
            else:
                data = nbt.NBTFile()
                data.name = "servers"
                data.tags.append(nbt.TAG_List(name="servers", type=nbt.TAG_Compound))
            # Получаем список серверов
            servers_list = data["servers"]
            # Создаем новую запись о сервере
            new_server = nbt.TAG_Compound()
            new_server.tags.append(nbt.TAG_String(name="name", value=server_name))
            new_server.tags.append(nbt.TAG_String(name="ip", value=f"{server_ip}"))
            new_server.tags.append(nbt.TAG_Byte(name="acceptTextures", value=1))
            # Добавляем в список
            servers_list.tags.append(new_server)
            with open(servers_dat, "wb") as f:
                data.write_file(buffer=f)
                return True
        except:
            print(f"Error adding server")
            return False


    # ====== MOD MANAGEMENT ======
    def _get_mods_dir(self, version_name):
        # version_name - реализация системы папок (каждая сборка в отдельной папке)
        game_dir = os.path.join(self.settings.get("path", self.minecraft_dir), version_name)
        return os.path.join(game_dir, "mods")


    def _load_user_mods_registry(self, version_name):
        """Returns a set of filenames that were added by the user."""
        registry_path = os.path.join(self.minecraft_dir, self.USER_MODS_FILE, version_name)
        if os.path.exists(registry_path):
            try:
                with open(registry_path, 'r', encoding='utf-8') as f:
                    return set(json.load(f))
            except: pass
        return set()


    def _save_user_mods_registry(self, version_name, registry: set):
        registry_path = os.path.join(self.minecraft_dir, self.USER_MODS_FILE, version_name)
        with open(registry_path, 'w', encoding='utf-8') as f:
            json.dump(list(registry), f, indent=2)


    def get_mods_list(self, version_name):
        """Returns list of {name, filename, is_user_mod} for all .jar files in mods dir."""
        mods_dir = self._get_mods_dir(version_name)
        user_mods = self._load_user_mods_registry(version_name)
        result = []
        if not os.path.exists(mods_dir):
            return result
        actual_jars = set()
        for fname in sorted(os.listdir(mods_dir)):
            if fname.lower().endswith('.jar'):
                actual_jars.add(fname)
                result.append({
                    'name': fname.replace('.jar', '').replace('-', ' ').replace('_', ' '),
                    'filename': fname,
                    'is_user_mod': fname in user_mods
                })
        # Auto-clean stale entries from user_mods registry
        stale = user_mods - actual_jars
        if stale:
            self._save_user_mods_registry(version_name, user_mods - stale)
        return result


    def add_user_mod(self, src_path, version_name):
        """Copy a .jar file to the selected profile after checking its Minecraft target."""
        try:
            if not src_path or not str(src_path).lower().endswith('.jar'):
                return {'success': False, 'error': 'Только .jar файлы!'}

            version_info = next((v for v in self.versions_data if v.get('name') == version_name), None)
            if not version_info:
                return {'success': False, 'error': 'Сначала выбери версию Minecraft в лаунчере.'}

            target_version = version_info.get('minecraft_version')
            try:
                with zipfile.ZipFile(src_path, 'r') as archive:
                    manifest_version = None
                    try:
                        manifest = archive.read('META-INF/MANIFEST.MF').decode('utf-8', 'replace')
                        for line in manifest.splitlines():
                            if line.lower().startswith('fabric-minecraft-version:'):
                                manifest_version = line.split(':', 1)[1].strip()
                                break
                    except KeyError:
                        pass

                    mod_metadata = {}
                    try:
                        mod_metadata = json.loads(archive.read('fabric.mod.json').decode('utf-8'))
                    except KeyError:
                        pass

                    if manifest_version and manifest_version != target_version:
                        return {
                            'success': False,
                            'error': f'Этот мод собран для Minecraft {manifest_version}. Выбери профиль Minecraft {manifest_version}, а не {target_version}.'
                        }

                    minecraft_dependency = (mod_metadata.get('depends') or {}).get('minecraft')
                    if minecraft_dependency and minecraft_dependency not in ('*', target_version):
                        if not manifest_version:
                            return {
                                'success': False,
                                'error': f'Мод указывает зависимость Minecraft {minecraft_dependency}; текущая версия — {target_version}.'
                            }
            except zipfile.BadZipFile:
                return {'success': False, 'error': 'Файл повреждён или не является корректным Fabric JAR.'}

            mods_dir = self._get_mods_dir(version_name)
            os.makedirs(mods_dir, exist_ok=True)
            fname = os.path.basename(src_path)
            dest = os.path.join(mods_dir, fname)
            shutil.copy2(src_path, dest)
            registry = self._load_user_mods_registry(version_name)
            registry.add(fname)
            self._save_user_mods_registry(version_name, registry)
            return {'success': True, 'filename': fname, 'minecraft_version': target_version}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def get_holyworld_events(self):
        """Read the publicly exposed HolyWorld event feed without credentials."""
        try:
            headers = {'User-Agent': 'XDlauncher/1.0', 'Accept': 'application/json'}
            events_response = requests.get('https://api.holyworld.me/v1/events', headers=headers, timeout=15)
            events_response.raise_for_status()
            payload = events_response.json()

            events = payload
            if isinstance(payload, dict):
                for key in ('events', 'data', 'items', 'result'):
                    if isinstance(payload.get(key), list):
                        events = payload[key]
                        break
                else:
                    events = [value for value in payload.values() if isinstance(value, dict)]

            servers = {}
            try:
                server_response = requests.get('https://api.holyworld.me/v1/servers', headers=headers, timeout=10)
                server_response.raise_for_status()
                server_payload = server_response.json()
                if isinstance(server_payload, dict):
                    servers = server_payload
            except Exception:
                pass

            if not isinstance(events, list):
                events = []
            return {
                'success': True,
                'events': events,
                'servers': servers,
                'updated_at': time.time(),
                'mines_note': 'HolyWorld: /warp mine1 — Верхний мир, /warp mine2 — Нижний мир и Энд. Базовое обновление автошахт — 10 минут, но инвестиции могут менять интервал. В публичном REST API нет отдельного точного таймера шахт.'
            }
        except Exception as exc:
            return {'success': False, 'events': [], 'servers': {}, 'error': str(exc)}

    def save_skin_texture(self, data_url):
        """Save the current 64x64 PNG skin into the launcher's local skin library."""
        try:
            encoded = str(data_url or "").split(",", 1)[-1]
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > 5 * 1024 * 1024 or raw[:8] != b"\x89PNG\r\n\x1a\n":
                raise ValueError("Нужен корректный PNG-файл размером до 5 МБ.")
            width, height = struct.unpack(">II", raw[16:24])
            if (width, height) != (64, 64):
                raise ValueError("Скин должен иметь размер 64×64 пикселя.")
            target_dir = os.path.join(self.minecraft_dir, "skins")
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, "custom-skin.png")
            with open(target, "wb") as stream:
                stream.write(raw)
            return {"success": True, "filename": os.path.basename(target), "path": target}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def import_cosmetic_png(self, filename, data_url):
        """Keep user-provided cosmetic PNG textures in a local library."""
        try:
            safe_name = os.path.basename(str(filename or "cosmetic.png"))
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", safe_name)
            if not safe_name.lower().endswith(".png"):
                return {"success": False, "error": "Косметику можно импортировать в формате PNG."}
            encoded = str(data_url or "").split(",", 1)[-1]
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > 10 * 1024 * 1024 or raw[:8] != b"\x89PNG\r\n\x1a\n":
                return {"success": False, "error": "Нужен корректный PNG-файл размером до 10 МБ."}
            if len(raw) < 24:
                return {"success": False, "error": "PNG-файл повреждён."}
            width, height = struct.unpack(">II", raw[16:24])
            if width < 1 or height < 1 or width > 4096 or height > 4096:
                return {"success": False, "error": "Размер текстуры должен быть от 1×1 до 4096×4096."}
            target_dir = os.path.join(self.minecraft_dir, "cosmetics")
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, safe_name)
            with open(target, "wb") as stream:
                stream.write(raw)
            return {"success": True, "filename": safe_name, "width": width, "height": height}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def list_cosmetics(self):
        target_dir = os.path.join(self.minecraft_dir, "cosmetics")
        if not os.path.isdir(target_dir):
            return []
        return sorted(name for name in os.listdir(target_dir) if name.lower().endswith(".png") and os.path.isfile(os.path.join(target_dir, name)))

    def install_xdvisuals(self, src_path):
        """Install only the XDvisuals Fabric mod into the dedicated 1.21.4 profile."""
        try:
            if not src_path or not str(src_path).lower().endswith('.jar'):
                return {'success': False, 'error': 'Выбери файл XDvisuals .jar.'}
            with zipfile.ZipFile(src_path, 'r') as archive:
                metadata = json.loads(archive.read('fabric.mod.json').decode('utf-8'))
            if metadata.get('id') != 'xdvisuals':
                return {'success': False, 'error': 'Это не XDvisuals: в fabric.mod.json не найден id xdvisuals.'}
            target_profile = 'Minecraft 1.21.4 (Fabric)'
            if not any(v.get('name') == target_profile and v.get('minecraft_version') == '1.21.4' for v in self.versions_data):
                self.get_versions_list()
            return self.add_user_mod(src_path, target_profile)
        except KeyError:
            return {'success': False, 'error': 'В архиве отсутствует fabric.mod.json — это не Fabric-мод XDvisuals.'}
        except zipfile.BadZipFile:
            return {'success': False, 'error': 'Файл не является корректным JAR-архивом.'}
        except Exception as exc:
            return {'success': False, 'error': str(exc)}

    # XD social account and friends backend (Supabase Auth + RLS-protected REST API).
    def _xd_auth_token(self):
        try:
            import keyring
            token = keyring.get_password("XDlauncher", "supabase_access_token") or ""
            refresh = keyring.get_password("XDlauncher", "supabase_refresh_token") or ""
        except Exception:
            return None
        expires_at = float(self.settings.get("xd_token_expires_at", 0) or 0)
        if token and expires_at > time.time() + 60:
            return token
        if not refresh:
            return None
        try:
            response = requests.post(
                XD_SUPABASE_URL + "/auth/v1/token",
                params={"grant_type": "refresh_token"},
                headers={"apikey": XD_SUPABASE_KEY, "Content-Type": "application/json"},
                json={"refresh_token": refresh}, timeout=15
            )
            response.raise_for_status()
            data = response.json()
            import keyring
            keyring.set_password("XDlauncher", "supabase_access_token", data.get("access_token", ""))
            keyring.set_password("XDlauncher", "supabase_refresh_token", data.get("refresh_token", refresh))
            self.save_settings({"xd_token_expires_at": time.time() + int(data.get("expires_in", 3600))})
            return data.get("access_token")
        except Exception:
            try:
                import keyring
                keyring.delete_password("XDlauncher", "supabase_access_token")
                keyring.delete_password("XDlauncher", "supabase_refresh_token")
            except Exception:
                pass
            self.save_settings({"xd_token_expires_at": 0})
            return None

    def _xd_request(self, method, endpoint, payload=None, params=None, prefer=None):
        token = self._xd_auth_token()
        if not token:
            return None, {"error": "Сначала войди или создай XD-аккаунт в разделе «Друзья»."}
        headers = {
            "apikey": XD_SUPABASE_KEY,
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json"
        }
        if prefer:
            headers["Prefer"] = prefer
        try:
            response = requests.request(
                method, XD_SUPABASE_URL + endpoint,
                headers=headers, json=payload, params=params, timeout=15
            )
            if response.status_code >= 400:
                try:
                    detail = response.json().get("message") or response.json().get("msg") or response.text
                except Exception:
                    detail = response.text
                return None, {"error": str(detail)[:400]}
            if not response.content:
                return {}, None
            return response.json(), None
        except Exception as exc:
            return None, {"error": str(exc)}

    def _xd_save_session(self, data):
        import keyring
        keyring.set_password("XDlauncher", "supabase_access_token", data.get("access_token", ""))
        keyring.set_password("XDlauncher", "supabase_refresh_token", data.get("refresh_token", ""))
        self.save_settings({"xd_token_expires_at": time.time() + int(data.get("expires_in", 3600))})

    def _xd_upsert_profile(self, user_id, username):
        result, error = self._xd_request(
            "POST", "/rest/v1/profiles",
            payload={"id": user_id, "username": username},
            params={"on_conflict": "id"},
            prefer="resolution=merge-duplicates,return=representation"
        )
        return error or {"success": True}

    def xd_social_register(self, email, password, username):
        email = str(email or "").strip()
        username = str(username or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", username):
            return {"success": False, "error": "Ник XD должен содержать 3–16 символов: латинские буквы, цифры или _."}
        if len(password or "") < 8:
            return {"success": False, "error": "Пароль XD-аккаунта должен содержать минимум 8 символов."}
        try:
            response = requests.post(
                XD_SUPABASE_URL + "/auth/v1/signup",
                headers={"apikey": XD_SUPABASE_KEY, "Content-Type": "application/json"},
                json={"email": email, "password": password, "data": {"username": username}},
                timeout=20
            )
            if response.status_code >= 400:
                try: detail = response.json().get("msg") or response.json().get("message") or response.text
                except Exception: detail = response.text
                return {"success": False, "error": str(detail)[:400]}
            data = response.json()
            if not data.get("access_token") or not data.get("user", {}).get("id"):
                return {"success": True, "confirmation_required": True, "message": "Аккаунт создан. Подтверди email по письму, затем войди в XD-аккаунт."}
            self._xd_save_session(data)
            profile = self._xd_upsert_profile(data["user"]["id"], username)
            if profile.get("error"):
                return {"success": False, "error": profile["error"]}
            self.save_settings({"xd_username": username, "xd_email": email})
            return {"success": True, "username": username}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def xd_social_login(self, email, password):
        try:
            response = requests.post(
                XD_SUPABASE_URL + "/auth/v1/token",
                params={"grant_type": "password"},
                headers={"apikey": XD_SUPABASE_KEY, "Content-Type": "application/json"},
                json={"email": str(email or "").strip(), "password": password},
                timeout=20
            )
            if response.status_code >= 400:
                try: detail = response.json().get("msg") or response.json().get("message") or response.text
                except Exception: detail = response.text
                return {"success": False, "error": str(detail)[:400]}
            data = response.json()
            self._xd_save_session(data)
            user_id = data.get("user", {}).get("id")
            profile, error = self._xd_request("GET", "/rest/v1/profiles", params={"select":"username","id":"eq."+str(user_id),"limit":"1"})
            if error:
                return {"success": False, "error": error["error"]}
            username = profile[0]["username"] if profile else str((data.get("user", {}).get("user_metadata") or {}).get("username") or "")
            if not username:
                return {"success": False, "error": "Профиль XD не найден. Повтори регистрацию или обратись в поддержку."}
            if not profile:
                created = self._xd_upsert_profile(user_id, username)
                if created.get("error"):
                    return {"success": False, "error": created["error"]}
            self.save_settings({"xd_username": username, "xd_email": str(email or "").strip()})
            return {"success": True, "username": username}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def xd_social_status(self):
        token = self._xd_auth_token()
        if not token:
            return {"success": True, "logged_in": False}
        response, error = self._xd_request("GET", "/auth/v1/user")
        if error:
            return {"success": True, "logged_in": False}
        return {"success": True, "logged_in": True, "username": self.settings.get("xd_username", ""), "email": self.settings.get("xd_email", "")}

    def xd_social_logout(self):
        token = self._xd_auth_token()
        if token:
            try:
                requests.post(XD_SUPABASE_URL + "/auth/v1/logout",
                    headers={"apikey": XD_SUPABASE_KEY, "Authorization": "Bearer " + token}, timeout=10)
            except Exception:
                pass
        try:
            import keyring
            for key in ("supabase_access_token", "supabase_refresh_token"):
                try: keyring.delete_password("XDlauncher", key)
                except Exception: pass
        except Exception:
            pass
        self.save_settings({"xd_token_expires_at": 0, "xd_username": "", "xd_email": ""})
        return {"success": True}

    def get_friends(self):
        status = self.xd_social_status()
        if not status.get("logged_in"):
            return {"success": False, "error": "Войди в XD-аккаунт, чтобы синхронизировать друзей между компьютерами."}
        me, error = self._xd_request("GET", "/auth/v1/user")
        if error: return {"success": False, "error": error["error"]}
        uid = me.get("id")
        rows, error = self._xd_request("GET", "/rest/v1/friendships",
            params={"select":"user_low,user_high","or":f"(user_low.eq.{uid},user_high.eq.{uid})"})
        if error: return {"success": False, "error": error["error"]}
        friend_ids = [r["user_high"] if r["user_low"] == uid else r["user_low"] for r in rows]
        friends = []
        if friend_ids:
            id_filter = "in.(" + ",".join(friend_ids) + ")"
            profiles, error = self._xd_request("GET", "/rest/v1/profiles", params={"select":"id,username","id":id_filter})
            if error: return {"success": False, "error": error["error"]}
            presence_rows, _ = self._xd_request("GET", "/rest/v1/player_presence",
                params={"select":"user_id,is_online,server_name,server_address,minecraft_version,last_seen,expires_at,share_coordinates","user_id":id_filter})
            presence_rows = presence_rows or []
            presence_by_id = {p["user_id"]:p for p in presence_rows}
            coord_rows, _ = self._xd_request("GET", "/rest/v1/player_coordinates",
                params={"select":"user_id,x,y,z","user_id":id_filter})
            coord_by_id = {p["user_id"]:p for p in (coord_rows or [])}
            now = time.time()
            for profile in profiles:
                p = presence_by_id.get(profile["id"], {})
                try: online = bool(p.get("is_online")) and __import__("datetime").datetime.fromisoformat(p.get("expires_at","").replace("Z","+00:00")).timestamp() > now
                except Exception: online = False
                coords = coord_by_id.get(profile["id"]) if p.get("share_coordinates") else None
                friends.append({
                    "username": profile["username"], "online": online,
                    "server": p.get("server_name") if online else None,
                    "address": p.get("server_address") if online else None,
                    "version": p.get("minecraft_version") if online else None,
                    "coordinates": coords if online else None
                })
        incoming, _ = self._xd_request("GET", "/rest/v1/friend_requests",
            params={"select":"id,sender_id,created_at","receiver_id":"eq."+uid,"status":"eq.pending"})
        incoming = incoming or []
        if incoming:
            ids = "in.(" + ",".join(r["sender_id"] for r in incoming) + ")"
            senders, _ = self._xd_request("GET", "/rest/v1/profiles", params={"select":"id,username","id":ids})
            names = {p["id"]:p["username"] for p in (senders or [])}
            for req in incoming: req["username"] = names.get(req["sender_id"], "Игрок")
        return {"success": True, "friends": friends, "requests": incoming,
            "presence_available": True, "presence_note":"Друзья синхронизируются через XD Cloud. Координаты видны только если друг разрешил их показ."}

    def add_friend(self, username):
        username = str(username or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", username):
            return {"success": False, "error": "Ник XD должен содержать 3–16 символов: латинские буквы, цифры или _."}
        me, error = self._xd_request("GET", "/auth/v1/user")
        if error: return {"success": False, "error": error["error"]}
        profiles, error = self._xd_request("GET", "/rest/v1/profiles",
            params={"select":"id,username","username":"ilike."+username,"limit":"1"})
        if error: return {"success": False, "error": error["error"]}
        if not profiles: return {"success": False, "error": "XD-игрок с таким ником не найден. Попроси друга создать XD-аккаунт."}
        receiver = profiles[0]["id"]
        if receiver == me["id"]: return {"success": False, "error": "Нельзя добавить самого себя."}
        result, error = self._xd_request("POST", "/rest/v1/friend_requests",
            payload={"sender_id":me["id"],"receiver_id":receiver},
            prefer="return=representation")
        if error: return {"success": False, "error": error["error"]}
        return {"success": True, "message":"Запрос в друзья отправлен."}

    def accept_friend_request(self, request_id):
        result, error = self._xd_request("POST", "/rest/v1/rpc/accept_friend_request", payload={"request_id":request_id})
        return {"success": not bool(error), "error": error.get("error") if error else None}

    def remove_friend(self, username):
        me, error = self._xd_request("GET", "/auth/v1/user")
        if error: return {"success": False, "error": error["error"]}
        profiles, error = self._xd_request("GET", "/rest/v1/profiles",
            params={"select":"id","username":"ilike."+str(username),"limit":"1"})
        if error: return {"success": False, "error": error["error"]}
        if not profiles: return {"success": False, "error":"Друг не найден."}
        a, b = sorted([me["id"], profiles[0]["id"]])
        _, error = self._xd_request("DELETE", "/rest/v1/friendships",
            params={"user_low":"eq."+a,"user_high":"eq."+b})
        return {"success": not bool(error), "error": error.get("error") if error else None}

    def set_xd_coordinate_sharing(self, enabled):
        enabled = bool(enabled)
        self.save_settings({"share_coordinates": enabled})
        me, error = self._xd_request("GET", "/auth/v1/user")
        if error:
            return {"success": False, "error": error["error"]}
        _, error = self._xd_request("PATCH", "/rest/v1/player_presence",
            payload={"share_coordinates": enabled},
            params={"user_id": "eq." + me["id"]})
        if error:
            return {"success": False, "error": error["error"]}
        if not enabled:
            self._xd_request("DELETE", "/rest/v1/player_coordinates",
                params={"user_id": "eq." + me["id"]})
        return {"success": True, "share_coordinates": enabled}

    def update_xd_presence(self, is_online=True, server_name=None, server_address=None, minecraft_version=None,
                           x=None, y=None, z=None, share_coordinates=False):
        me, error = self._xd_request("GET", "/auth/v1/user")
        if error: return {"success": False, "error": error["error"]}
        now = time.time()
        import datetime
        stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat()
        expiry = datetime.datetime.fromtimestamp(now + 120, datetime.timezone.utc).isoformat()
        payload = {"user_id":me["id"],"is_online":bool(is_online),"server_name":server_name if is_online else None,
            "server_address":server_address if is_online else None,"minecraft_version":minecraft_version if is_online else None,
            "share_coordinates":bool(share_coordinates) if is_online else False,"last_seen":stamp,"expires_at":expiry}
        existing, _ = self._xd_request("GET", "/rest/v1/player_presence",
            params={"select":"user_id","user_id":"eq."+me["id"],"limit":"1"})
        if is_online and not any((server_name, server_address)):
            heartbeat = {"is_online":True,"share_coordinates":bool(share_coordinates),
                "last_seen":stamp,"expires_at":expiry}
            if minecraft_version is not None:
                heartbeat["minecraft_version"] = minecraft_version
            if existing:
                _, error = self._xd_request("PATCH", "/rest/v1/player_presence",
                    payload=heartbeat, params={"user_id":"eq."+me["id"]})
            else:
                _, error = self._xd_request("POST", "/rest/v1/player_presence",
                    payload=payload, params={"on_conflict":"user_id"},
                    prefer="resolution=merge-duplicates,return=minimal")
        else:
            _, error = self._xd_request("POST", "/rest/v1/player_presence", payload=payload,
                params={"on_conflict":"user_id"}, prefer="resolution=merge-duplicates,return=minimal")
        if error: return {"success":False,"error":error["error"]}
        if is_online and share_coordinates and all(v is not None for v in (x,y,z)):
            _, error = self._xd_request("POST", "/rest/v1/player_coordinates",
                payload={"user_id":me["id"],"x":float(x),"y":float(y),"z":float(z),"updated_at":stamp},
                params={"on_conflict":"user_id"}, prefer="resolution=merge-duplicates,return=minimal")
            if error: return {"success":False,"error":error["error"]}
        elif not is_online or not share_coordinates:
            self._xd_request("DELETE", "/rest/v1/player_coordinates", params={"user_id":"eq."+me["id"]})
        return {"success":True}

    def delete_user_mod(self, filename, version_name):
        """Delete a user-added mod from the mods folder."""
        try:
            registry = self._load_user_mods_registry(version_name)
            if filename not in registry:
                return {'success': False, 'error': 'Нельзя удалить мод из модпака'}
            mods_dir = self._get_mods_dir(version_name)
            path = os.path.join(mods_dir, filename)
            if os.path.exists(path):
                os.remove(path)
            registry.discard(filename)
            self._save_user_mods_registry(registry, version_name)
            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}


    def pick_jar_file(self, version_name):
        """Open file dialog to pick a .jar file."""
        root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
        path = filedialog.askopenfilename(
            initialdir=self._get_mods_dir(version_name),
            filetypes=[("JAR files", "*.jar")]
        )
        root.destroy()
        return path.replace("/", "\\") if path else None


    # Для работы authlib-injector в пакете
    def resource_path(self, relative_path):
        """Возвращает абсолютный путь к файлу, учитывая режим работы (exe или скрипт)."""
        try:
            # PyInstaller создает временную папку _MEIPASS и сохраняет ее путь в атрибуте sys._MEIPASS
            base_path = sys._MEIPASS
        except AttributeError:
            # Если программа запущена как обычный скрипт, а не как exe, используем текущую директорию
            base_path = os.path.abspath(".")
        return os.path.join(base_path, relative_path)


    # def on_version_selected(self, version_id):
    #     """Обработка выбора версии на Python стороне"""
    #     print(f"Выбрана версия: {version_id}")
    #     return f"Выбрана версия {version_id}"


    # Получение списка версий с облака или из сохранённого файла конфигурации
    def get_versions_list(self):
        """Return all official Minecraft releases, with featured versions first."""
        featured = ("1.16.5", "1.21.4", "1.21.11")
        try:
            official = minecraft_launcher_lib.utils.get_version_list()
            releases = [item for item in official if item.get("type") == "release" and item.get("id")]
            available = {item["id"] for item in releases}
            ordered = [v for v in featured if v in available]
            ordered.extend(item["id"] for item in releases if item["id"] not in featured)
            self.versions_data = [
                {
                    "name": f"Minecraft {version} (Fabric)",
                    "modloader": "fabric",
                    "minecraft_version": version,
                    "modloader_version": "",
                    "id_archive": "",
                    "serv_entry": "",
                    "modloader-id": ""
                }
                for version in ordered
            ]
        except Exception as exc:
            self.versions_data = [
                {
                    "name": f"Minecraft {version} (Fabric)",
                    "modloader": "fabric",
                    "minecraft_version": version,
                    "modloader_version": "",
                    "id_archive": "",
                    "serv_entry": "",
                    "modloader-id": ""
                }
                for version in featured
            ]
            print(f"Не удалось получить полный список версий Minecraft: {exc}")
        self.save_versions_file({}, self.versions_data, self.versions_file)
        return self.versions_data


    def notnaV(self, value):
        """Аналог pd.notna() для одного значения"""
        if value is None:
            return False
        if isinstance(value, float) and math.isnan(value):
            return False
        if isinstance(value, (str, bytes)) and value == '':
            return False
        return True
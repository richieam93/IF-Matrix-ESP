import tkinter as tk
import configparser
import requests
import os
import threading
import time
import subprocess  # Für den Neustart des Skripts
from tkinter import ttk, messagebox

CONFIG_FILE = 'matrix_config.ini'

class MatrixController:
    def __init__(self, root):
        self.root = root
        self.root.title("Matrix Controller")
        self.root.geometry("400x400")  # Setzt eine Startgröße für das Hauptfenster

        # Zustand/Variablen
        self.config = None
        self.esp32_ip = "192.168.1.162"
        self.photo_directory = ""
        self.text_matrix1 = "Willkommen"
        self.intensity1 = 0
        self.intensity2 = 0
        self.intensity3 = 0
        self.effect1 = 0       # 0=statisch, 1=scroll left, 2=scroll right
        self.speed1 = 25       # FrameDelay für Parola (kleiner = schneller)
        self.repeat_pause1 = 5  # Wiederholpause für Matrix 1 in Sekunden
        self.display_duration = 2 # Anzeige Dauer in Minuten
        self.alignment1 = 1      # 0=links, 1=zentriert, 2=rechts

        # interner Zustand
        self.last_displayed_photo_number = None
        self.photo_watcher_thread = None
        self.stop_photo_watcher = threading.Event()
        self.display_timer = None
        self.scroll_thread = None  # Thread für den Scroll-Effekt
        self.stop_scroll = threading.Event()  # Event zum Stoppen des Scroll-Threads

        # Konfiguration laden
        self.load_config()

        # GUI
        self.create_gui()

        # Watcher starten (falls Pfad vorhanden und gültig)
        if self.photo_directory and os.path.isdir(self.photo_directory):
            self.start_photo_watcher()
        elif self.photo_directory:
            messagebox.showwarning("Verzeichnis nicht gefunden", f"Das eingestellte Foto-Verzeichnis existiert nicht:\n{self.photo_directory}")

        # Auto-Save alle 5 Minuten
        self.auto_save_config()

        # Beim Start initiale Anzeigen setzen (optional, versucht Verbindungsaufbau)
        self.try_apply_initial_state()

    # ---------------- GUI ----------------

    def create_gui(self):
        wrapper = tk.Frame(self.root, padx=10, pady=10)
        wrapper.pack(fill=tk.BOTH, expand=True)

        tk.Label(wrapper, text="Matrix Controller", font=("Arial", 16, "bold")).pack(pady=10)

        self.matrix_settings_button = tk.Button(wrapper, text="Matrix Einstellungen", command=self.open_matrix_settings, width=30)
        self.matrix_settings_button.pack(pady=8)

        self.send_text1_button = tk.Button(wrapper, text="Text Matrix 1 jetzt senden", command=self.send_text1_now, width=30)
        self.send_text1_button.pack(pady=8)

        self.force_scan_button = tk.Button(wrapper, text="Foto-Ordner jetzt prüfen", command=self.scan_photo_directory_once, width=30)
        self.force_scan_button.pack(pady=8)

        self.restart_button = tk.Button(wrapper, text="ESP32 Neustarten", command=self.restart_esp32, width=30)
        self.restart_button.pack(pady=8)

        self.exit_button = tk.Button(wrapper, text="Software Beenden", command=self.close_software, width=30)
        self.exit_button.pack(pady=8)

    def open_matrix_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Matrix Einstellungen")
        win.geometry("400x600")  # Angepasste Fenstergröße
        win.transient(self.root)  # Fenster bleibt über dem Hauptfenster
        win.grab_set()  # Modalität

        pad = dict(padx=6, pady=4)

        # IP
        tk.Label(win, text="ESP32 IP-Adresse:").grid(row=0, column=0, sticky=tk.W, **pad)
        esp32_ip_entry = tk.Entry(win, width=30)
        esp32_ip_entry.insert(0, self.esp32_ip)
        esp32_ip_entry.grid(row=0, column=1, sticky=tk.E, **pad)

        # Text Matrix 1
        tk.Label(win, text="Text Matrix 1:").grid(row=1, column=0, sticky=tk.W, **pad)
        text1_entry = tk.Entry(win, width=30)
        text1_entry.insert(0, self.text_matrix1)
        text1_entry.grid(row=1, column=1, sticky=tk.E, **pad)

        # Effekt Matrix 1
        tk.Label(win, text="Effekt Matrix 1 (0=statisch, 1=links, 2=rechts):").grid(row=2, column=0, sticky=tk.W, **pad)
        effect1_spin = tk.Spinbox(win, from_=0, to=2, width=5)
        effect1_spin.delete(0, tk.END)
        effect1_spin.insert(0, str(self.effect1))
        effect1_spin.grid(row=2, column=1, sticky=tk.W, **pad)

        # Geschwindigkeit Matrix 1
        tk.Label(win, text="Geschwindigkeit Matrix 1 (FrameDelay):").grid(row=3, column=0, sticky=tk.W, **pad)
        speed1_spin = tk.Spinbox(win, from_=0, to=200, width=5)  # Bereich für FrameDelay ggf. anpassen
        speed1_spin.delete(0, tk.END)
        speed1_spin.insert(0, str(self.speed1))
        speed1_spin.grid(row=3, column=1, sticky=tk.W, **pad)
        
        # Textausrichtung Matrix 1
        tk.Label(win, text="Textausrichtung Matrix 1 (0=links, 1=zentriert, 2=rechts):").grid(row=4, column=0, sticky=tk.W, **pad)
        alignment1_spin = tk.Spinbox(win, from_=0, to=2, width=5)
        alignment1_spin.delete(0, tk.END)
        alignment1_spin.insert(0, str(self.alignment1))
        alignment1_spin.grid(row=4, column=1, sticky=tk.W, **pad)

        # Wiederholpause Matrix 1
        tk.Label(win, text="Wiederholpause Matrix 1 (Sekunden):").grid(row=5, column=0, sticky=tk.W, **pad)
        repeat_pause1_spin = tk.Spinbox(win, from_=0, to=600, width=5)  # Maximal 10 Minuten
        repeat_pause1_spin.delete(0, tk.END)
        repeat_pause1_spin.insert(0, str(self.repeat_pause1))
        repeat_pause1_spin.grid(row=5, column=1, sticky=tk.W, **pad)

        # Anzeige-Dauer
        tk.Label(win, text="Anzeige-Dauer (Minuten):").grid(row=6, column=0, sticky=tk.W, **pad)
        display_duration_spin = tk.Spinbox(win, from_=1, to=300, width=5) # Bereich ggf. anpassen
        display_duration_spin.delete(0, tk.END)
        display_duration_spin.insert(0, str(self.display_duration))
        display_duration_spin.grid(row=6, column=1, sticky=tk.W, **pad)

        # Intensitäten
        tk.Label(win, text="Intensität Matrix 1 (0–15):").grid(row=7, column=0, sticky=tk.W, **pad)
        intensity1_spin = tk.Spinbox(win, from_=0, to=15, width=5)
        intensity1_spin.delete(0, tk.END)
        intensity1_spin.insert(0, str(self.intensity1))
        intensity1_spin.grid(row=7, column=1, sticky=tk.W, **pad)

        tk.Label(win, text="Intensität Matrix 2 (0–15):").grid(row=8, column=0, sticky=tk.W, **pad)
        intensity2_spin = tk.Spinbox(win, from_=0, to=15, width=5)
        intensity2_spin.delete(0, tk.END)
        intensity2_spin.insert(0, str(self.intensity2))
        intensity2_spin.grid(row=8, column=1, sticky=tk.W, **pad)

        tk.Label(win, text="Intensität Matrix 3 (0–15):").grid(row=9, column=0, sticky=tk.W, **pad)
        intensity3_spin = tk.Spinbox(win, from_=0, to=15, width=5)
        intensity3_spin.delete(0, tk.END)
        intensity3_spin.insert(0, str(self.intensity3))
        intensity3_spin.grid(row=9, column=1, sticky=tk.W, **pad)

        # Foto-Verzeichnis
        tk.Label(win, text="Foto-Verzeichnis:").grid(row=10, column=0, sticky=tk.W, **pad)
        photo_dir_entry = tk.Entry(win, width=30)
        photo_dir_entry.insert(0, self.photo_directory)
        photo_dir_entry.grid(row=10, column=1, sticky=tk.E, **pad)

        # Buttons
        def save_matrix_settings():
            offline_data = {
                'esp32_ip': esp32_ip_entry.get().strip(),
                'text_matrix1': text1_entry.get(),
                'effect1': int(effect1_spin.get()),
                'speed1': int(speed1_spin.get()),
                'repeat_pause1': int(repeat_pause1_spin.get()),
                'display_duration': int(display_duration_spin.get()),
                'intensity1': int(intensity1_spin.get()),
                'intensity2': int(intensity2_spin.get()),
                'intensity3': int(intensity3_spin.get()),
                'alignment1': int(alignment1_spin.get()),
                'photo_directory': photo_dir_entry.get().strip(),
            }

            # Wende lokal an
            self.esp32_ip = offline_data['esp32_ip']
            self.text_matrix1 = offline_data['text_matrix1']
            self.effect1 = offline_data['effect1']
            self.speed1 = offline_data['speed1']
            self.repeat_pause1 = offline_data['repeat_pause1']
            self.display_duration = offline_data['display_duration']
            self.intensity1 = offline_data['intensity1']
            self.intensity2 = offline_data['intensity2']
            self.intensity3 = offline_data['intensity3']
            self.alignment1 = offline_data['alignment1']
            new_dir = offline_data['photo_directory']

            # Sende an ESP32 (sofern online)
            ok_all = True
            ok_all &= self.send_intensity(1, self.intensity1)
            ok_all &= self.send_intensity(2, self.intensity2)
            ok_all &= self.send_intensity(3, self.intensity3)
            ok_all &= self.send_m1_mode(self.effect1)
            ok_all &= self.send_m1_speed(self.speed1)
            ok_all &= self.send_m1_alignment(self.alignment1)
            ok_all &= self.send_text1(self.text_matrix1)

            # Speichern der Konfiguration
            self.save_config()

            # Fotowatcher ggf. neu starten, wenn Pfad sich ändert oder ungültig wird
            if new_dir != self.photo_directory:
                self.photo_directory = new_dir
                self.restart_photo_watcher()
                if not os.path.isdir(self.photo_directory):
                    messagebox.showwarning("Verzeichnis nicht gefunden", f"Das Foto-Verzeichnis existiert nicht oder ist ungültig:\n{self.photo_directory}")

            win.destroy()

        save_btn = tk.Button(win, text="Speichern", command=save_matrix_settings, width=20)
        save_btn.grid(row=11, column=0, columnspan=2, pady=10)

    # ---------------- Konfiguration ----------------

    def load_config(self):
        self.config = configparser.ConfigParser()
        if os.path.exists(CONFIG_FILE):
            try:
                self.config.read(CONFIG_FILE)
            except configparser.Error:
                print(f"Fehler beim Lesen der Konfigurationsdatei '{CONFIG_FILE}'. Erstelle Standardkonfiguration.")
                self.create_default_config()
                self.config.read(CONFIG_FILE)
        else:
            print(f"Konfigurationsdatei '{CONFIG_FILE}' nicht gefunden. Erstelle Standardkonfiguration.")
            self.create_default_config()
            self.config.read(CONFIG_FILE)

        self.esp32_ip = self.config.get('Matrix', 'esp32_ip', fallback='192.168.1.162')
        self.text_matrix1 = self.config.get('Matrix', 'text_matrix1', fallback='Willkommen')
        self.intensity1 = self.config.getint('Matrix', 'intensity1', fallback=0)
        self.intensity2 = self.config.getint('Matrix', 'intensity2', fallback=0)
        self.intensity3 = self.config.getint('Matrix', 'intensity3', fallback=0)
        self.effect1 = self.config.getint('Matrix', 'effect1', fallback=0)
        self.speed1 = self.config.getint('Matrix', 'speed1', fallback=25)
        self.repeat_pause1 = self.config.getint('Matrix', 'repeat_pause1', fallback=5)
        self.display_duration = self.config.getint('Matrix', 'display_duration', fallback=2)
        self.alignment1 = self.config.getint('Matrix', 'alignment1', fallback=1)
        self.photo_directory = self.config.get('Pfade', 'photo_directory', fallback='')

    def save_config(self):
        if self.config is None:
            self.config = configparser.ConfigParser()

        if not self.config.has_section('Matrix'):
            self.config.add_section('Matrix')
        if not self.config.has_section('Pfade'):
            self.config.add_section('Pfade')

        self.config['Matrix']['esp32_ip'] = self.esp32_ip
        self.config['Matrix']['text_matrix1'] = self.text_matrix1
        self.config['Matrix']['intensity1'] = str(self.intensity1)
        self.config['Matrix']['intensity2'] = str(self.intensity2)
        self.config['Matrix']['intensity3'] = str(self.intensity3)
        self.config['Matrix']['effect1'] = str(self.effect1)
        self.config['Matrix']['speed1'] = str(self.speed1)
        self.config['Matrix']['repeat_pause1'] = str(self.repeat_pause1)
        self.config['Matrix']['display_duration'] = str(self.display_duration)
        self.config['Matrix']['alignment1'] = str(self.alignment1)
        self.config['Pfade']['photo_directory'] = self.photo_directory

        with open(CONFIG_FILE, 'w') as f:
            self.config.write(f)
        print("Konfiguration gespeichert.")

    def create_default_config(self):
        cfg = configparser.ConfigParser()
        cfg['Matrix'] = {
            'esp32_ip': '192.168.1.162',
            'text_matrix1': 'Willkommen',
            'intensity1': '0',
            'intensity2': '0',
            'intensity3': '0',
            'effect1': '0',  # 0=statisch
            'speed1': '25',  # Standardgeschwindigkeit
            'repeat_pause1': '5', # 5 Sekunden Pause
            'display_duration': '2', # 2 Minuten
            'alignment1': '1', # Zentriert
        }
        cfg['Pfade'] = {
            'photo_directory': ''
        }
        with open(CONFIG_FILE, 'w') as f:
            cfg.write(f)
        print(f"Konfigurationsdatei '{CONFIG_FILE}' erstellt.")

    def auto_save_config(self):
        self.save_config()
        self.root.after(300000, self.auto_save_config)  # 5 Minuten (300000 ms)

    # ---------------- HTTP / ESP32 Kommunikation ----------------

    def _http_get(self, path, params=None):
        url = f"http://{self.esp32_ip}{path}"
        try:
            r = requests.get(url, params=params, timeout=5)  # Timeout nach 5 Sekunden
            r.raise_for_status()  # Löst eine Exception aus bei schlechten Statuscodes (4xx oder 5xx)
            return True
        except requests.RequestException as e:
            print(f"HTTP Fehler: {e} ({url})")
            return False

    def send_text1(self, text):
        """ Sendet Text an Matrix 1. """
        return self._http_get("/set_text1", {"value": text})

    def send_m1_mode(self, mode):
        """ Sendet den Anzeigemodus (statisch/scroll) für Matrix 1. """
        return self._http_get("/set_m1_mode", {"value": str(mode)})

    def send_m1_speed(self, speed):
        """ Sendet die Scroll-Geschwindigkeit für Matrix 1. """
        return self._http_get("/set_m1_speed", {"value": str(speed)})
        
    def send_m1_alignment(self, alignment):
        """ Sendet die Textausrichtung für Matrix 1. """
        return self._http_get("/set_m1_alignment", {"value": str(alignment)})

    def send_bignum(self, value):
        """ Sendet eine Zahl zur Anzeige als große Ziffer auf Matrix 2 & 3. """
        return self._http_get("/set_bignum", {"value": str(value)})

    def send_intensity(self, matrix, value):
        """ Sendet Intensitätswert (0-15) an eine bestimmte Matrix. """
        return self._http_get("/set_intensity", {"matrix": str(matrix), "value": str(value)})

    def clear_matrices(self):
        """ Sendet den Befehl zum Löschen der Matrizen. """
        return self._http_get("/clear_matrices")
    
    def restart_esp32(self):
        """ Sendet den Befehl zum Neustarten des ESP32. """
        if not self._http_get("/restart"):
            messagebox.showerror("Fehler", "Konnte ESP32 nicht neu starten (offline?).")
        else:
            messagebox.showinfo("Info", "ESP32 wird neu gestartet. Bitte warten Sie, bis die Software neu startet...")
            self.restart_script()

    def send_all_parameters(self):
        """ Sendet alle Parameter an den ESP32. """
        ok_all = True
        ok_all &= self.send_intensity(1, self.intensity1)
        ok_all &= self.send_intensity(2, self.intensity2)
        ok_all &= self.send_intensity(3, self.intensity3)
        ok_all &= self.send_m1_mode(self.effect1)
        ok_all &= self.send_m1_speed(self.speed1)
        ok_all &= self.send_m1_alignment(self.alignment1)
        ok_all &= self.send_text1(self.text_matrix1)
        return ok_all

    def send_text1_now(self):
        """ Löst sofortiges Senden des aktuellen Textes für Matrix 1 aus. """
        if not self.send_all_parameters():
            messagebox.showerror("Fehler", "Konnte Parameter nicht an ESP32 senden (ESP32 offline?).")

    def send_ping(self):
        """ Sendet einen Ping-Request an den ESP32. """
        return self._http_get("/ping")

    def try_apply_initial_state(self):
        """ Versucht, alle aktuellen Einstellungen beim Start an den ESP32 zu senden. """
        print("Versuche, initiale Zustände an ESP32 zu senden...")
        if not self.send_ping():
            print("ESP32 ist offline. Initiale Zustände werden lokal gespeichert und beim nächsten Senden angewendet.")
            return

        # Sende alle Einstellungen, wenn ESP32 erreichbar ist
        self.send_all_parameters()

        # Falls bereits Fotos vorhanden, initial anzeigen
        if self.photo_directory and os.path.isdir(self.photo_directory):
            latest = self.get_latest_photo_number(self.photo_directory)
            if latest is not None:
                self.display_photo_number(latest)
        else:
            print("Kein gültiges Foto-Verzeichnis gesetzt für initiale Anzeige.")

    # ---------------- Foto-Verzeichnis Watcher ----------------

    def start_photo_watcher(self):
        """ Startet den Thread, der das Foto-Verzeichnis überwacht. """
        if self.photo_watcher_thread and self.photo_watcher_thread.is_alive():
            print("Foto-Watcher läuft bereits.")
            return
        if not self.photo_directory or not os.path.isdir(self.photo_directory):
            print(f"Foto-Verzeichnis ungültig oder nicht gesetzt: {self.photo_directory}")
            return

        self.stop_photo_watcher.clear()
        self.photo_watcher_thread = threading.Thread(target=self._photo_watcher_worker, daemon=True)
        self.photo_watcher_thread.start()
        print("Foto-Watcher gestartet.")

    def stop_photo_watcher_thread(self):
        """ Stoppt den Foto-Watcher-Thread sauber. """
        if self.photo_watcher_thread and self.photo_watcher_thread.is_alive():
            self.stop_photo_watcher.set()
            self.photo_watcher_thread.join(timeout=2.0)  # Wartet max 2 Sekunden auf Beendigung

    def restart_photo_watcher(self):
        """ Stoppt den alten Watcher und startet einen neuen (falls nötig). """
        self.stop_photo_watcher_thread()
        self.last_displayed_photo_number = None  # Reset, damit die aktuelle Zahl neu gesendet wird
        self.start_photo_watcher()  # Startet neuen Thread, falls Verzeichnis gültig

    def _photo_watcher_worker(self):
        """ Arbeitseinheit des Foto-Watcher-Threads. """
        print("Foto-Watcher Worker gestartet.")
        while not self.stop_photo_watcher.is_set():
            if self.photo_directory and os.path.isdir(self.photo_directory):
                latest = self.get_latest_photo_number(self.photo_directory)
                if latest is not None and latest != self.last_displayed_photo_number:
                    print(f"Neue Foto-Nummer gefunden: {latest}")
                    self.display_photo_number(latest)
            else:
                # Verzeichnis ist nicht mehr gültig, stoppe Watcher und informiere
                if self.photo_directory:  # Nur anzeigen, wenn vorher ein Verzeichnis gesetzt war
                    print(f"Foto-Verzeichnis ungültig oder nicht gefunden: {self.photo_directory}. Watcher stoppt.")
                    self.stop_photo_watcher.set()  # Stoppt die Schleife

            time.sleep(1.0)  # Prüfe alle 1 Sekunde
        print("Foto-Watcher Worker beendet.")

    def scan_photo_directory_once(self):
        """ Führt eine manuelle Überprüfung des Foto-Verzeichnisses durch. """
        if not self.photo_directory:
            messagebox.showinfo("Info", "Kein Foto-Verzeichnis gesetzt.")
            return
        if not os.path.isdir(self.photo_directory):
            messagebox.showerror("Fehler", f"Der Foto-Pfad existiert nicht oder ist kein Verzeichnis:\n{self.photo_directory}")
            return

        latest = self.get_latest_photo_number(self.photo_directory)
        if latest is None:
            messagebox.showinfo("Info", "Keine JPG-Dateien mit numerischem Namen gefunden.")
            return

        self.display_photo_number(latest)
        messagebox.showinfo("OK", f"Letzte Foto-Nummer gesendet: {latest}")

    # ---------------- Hilfsfunktionen für Fotos ----------------

    def get_latest_photo_number(self, directory):
        """
        Findet die neueste Fotonummer im angegebenen Verzeichnis.
        Sucht nach .jpg Dateien, deren Name eine reine Zahl ist.
        Gibt die größte Zahl (als Integer) zurück oder None, wenn keine gefunden.
        """
        if not directory or not os.path.isdir(directory):
            return None

        numeric_files = []
        try:
            for f in os.listdir(directory):
                if f.lower().endswith('.jpg'):
                    stem = os.path.splitext(f)[0]  # Dateiname ohne Endung
                    if stem.isdigit():  # Nur wenn der Name rein numerisch ist
                        numeric_files.append((int(stem), f))  # Speichere als (Zahl, Dateiname) Tupel
        except Exception as e:
            print(f"Fehler beim Auflisten des Verzeichnisses {directory}: {e}")
            return None

        if not numeric_files:
            return None

        # Sortiere basierend auf der Zahl (erstes Element des Tupels)
        numeric_files.sort(key=lambda item: item[0])

        latest_number = numeric_files[-1][0]  # Hole die größte Zahl
        return latest_number

    # ---------------- Matrix-Anzeige ----------------

    def display_photo_number(self, number):
        """ Zeigt die Fotonummer auf den Matrizen an und startet ggf. den Scroll-Effekt. """
        self.last_displayed_photo_number = number

        # 1. Alle Parameter an ESP32 senden
        if not self.send_all_parameters():
            print("Fehler beim Senden der Parameter an den ESP32.")
            return

        # 2. BigNumber anzeigen
        self.send_bignum(number)

        # 3. Scroll-Effekt starten (falls eingestellt)
        if self.effect1 != 0:
            self.start_scrolling()
        else:
            self.send_text1(self.text_matrix1)

        # 4. Timer starten
        self.start_display_timer()

    def start_scrolling(self):
        """ Startet den Scroll-Effekt für Matrix 1. """
        self.stop_scroll_thread()  # Alten Thread stoppen

        def scroll_worker():
            while not self.stop_scroll.is_set():
                # Sendet den Anzeigemodus, die Geschwindigkeit und den Text
                self.send_m1_mode(self.effect1)
                self.send_m1_speed(self.speed1)
                self.send_m1_alignment(self.alignment1)
                self.send_text1(self.text_matrix1)
                time.sleep(self.repeat_pause1)  # Wartezeit zwischen den Wiederholungen
            print("Scroll-Thread beendet.")

        self.stop_scroll.clear()
        self.scroll_thread = threading.Thread(target=scroll_worker, daemon=True)
        self.scroll_thread.start()
        print("Scroll-Thread gestartet.")

    def stop_scroll_thread(self):
        """ Stoppt den Scroll-Thread. """
        if self.scroll_thread and self.scroll_thread.is_alive():
            print("Stoppe Scroll-Thread...")
            self.stop_scroll.set()
            self.scroll_thread.join(timeout=2.0)

    def start_display_timer(self):
        """ Startet den Timer zum Löschen der Matrizen. """
        if self.display_timer:
            self.root.after_cancel(self.display_timer)  # Alten Timer stoppen

        self.display_timer = self.root.after(int(self.display_duration * 60000), self.clear_display)

    def clear_display(self):
        """ Löscht die Anzeigen auf den Matrizen und stoppt den Scroll-Effekt. """
        print("Lösche die Anzeigen...")
        self.stop_scroll_thread()  # Scroll-Effekt stoppen
        self.clear_matrices()
        self.display_timer = None
        
    def send_m1_alignment(self, alignment):
        """ Sendet die Textausrichtung für Matrix 1. """
        return self._http_get("/set_m1_alignment", {"value": str(alignment)})

    def restart_script(self):
        """ Startet das Python Skript neu. """
        print("Starte das Skript neu...")
        try:
            # Starte das Skript in einem neuen Prozess
            subprocess.Popen(['python', __file__])
            self.root.destroy()  # Schliesse das aktuelle Fenster
            os._exit(0)  # Beende den aktuellen Prozess
        except Exception as e:
            messagebox.showerror("Fehler", f"Neustart des Skripts fehlgeschlagen: {e}")

    def restart_esp32(self):
        """ Startet den ESP32 neu und startet das Skript neu. """
        if messagebox.askokcancel("Neustart", "Möchten Sie den ESP32 und die Software wirklich neu starten?"):
            if not self._http_get("/restart"):
                messagebox.showerror("Fehler", "Konnte ESP32 nicht neu starten (offline?).")
            else:
                messagebox.showinfo("Info", "ESP32 wird neu gestartet. Die Software wird ebenfalls neu gestartet.")
                self.root.after(5000, self.restart_script)  # Starte das Skript nach 5 Sekunden neu

    # ---------------- Programmende ----------------

    def close_software(self):
        """ Beendet die Anwendung sauber. """
        if messagebox.askokcancel("Beenden", "Möchten Sie die Software wirklich beenden?"):
            self.save_config()
            self.stop_photo_watcher_thread()
            self.stop_scroll_thread()
            self.root.destroy()
            os._exit(0)  # Erzwingt Beendigung aller Threads

# ------------ Hauptausführung ------------
if __name__ == "__main__":
    root = tk.Tk()
    app = MatrixController(root)
    root.protocol("WM_DELETE_WINDOW", app.close_software)
    root.mainloop()

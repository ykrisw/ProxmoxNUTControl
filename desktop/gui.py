import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, filedialog, font
import webbrowser

import client

ERRORS = {
'host':'Sprawdź nazwę hosta, użytkownika i port SSH (1–65535).|Check host, user and SSH port (1–65535).',
'login':'Sprawdź użytkownika, hasło lub klucz SSH.|Check SSH user, password or key.',
'key':'Sprawdź plik klucza prywatnego i jego hasło.|Check the private key file and passphrase.',
'password':'Podaj dwa zgodne hasła panelu (1–256 znaków).|Enter two matching panel passwords (1–256 characters).',
'port':'Wybierz wolny port HTTPS 1024–65535 poza 3493 i 8006.|Choose a free HTTPS port 1024–65535 except 3493 and 8006.',
'cidr':'Podaj prywatną podsieć IPv4 obejmującą ten komputer, np. 192.168.1.0/24.|Enter a private IPv4 network including this PC, e.g. 192.168.1.0/24.',
'changed':'Klucz hosta SSH zmienił się. Połączenie zablokowane. Zweryfikuj host w konsoli.|SSH host key changed. Connection blocked. Verify the host at the console.',
'cancel':'Anulowano.|Cancelled.',
'digest':'Uszkodzony pakiet. Pobierz instalator ponownie.|Damaged package. Download the installer again.',
'root':'Wymagany root lub sudo bez hasła.|Use root or passwordless sudo.',
'system':'Sprawdź samodzielny PVE 9, pve-guests, narzędzia systemowe i stan hosta.|Check standalone PVE 9, pve-guests, system tools and host state.',
'address':'Użyj bezpośredniego prywatnego IPv4 aktywnego interfejsu PVE.|Use the private IPv4 of an active PVE interface.',
'space':'Wymagane wolne 512 MiB w /var i 32 MiB w /root.|Free 512 MiB in /var and 32 MiB in /root.',
'busy':'Trwa inna operacja. Spróbuj później.|Another operation is active. Try again later.',
'exists':'Wykryto instalację lub trwające usuwanie. Sprawdź połączenie i wersję.|Installation or purge detected. Check connection and version.',
'upgrade':'Aktualizacja wymaga zainstalowanej wersji 1.0.4.|Update requires installed version 1.0.4.',
'missing':'Brak rozpoznanej instalacji. Sprawdź host.|No supported installation. Check the host.',
'power':'Sprawdź zasilanie sieciowe, łączność UPS, FSD i oczekujące odzyskiwanie.|Check mains, UPS connectivity, FSD and pending recovery.',
'conflict':'Sprawdź istniejący NUT, port 3493, konto pnc i pliki instalacji. Nie usuwaj cudzych danych.|Check existing NUT, port 3493, pnc account and files. Preserve unrelated data.',
'reserved':'W /root są inne pliki o tej nazwie. Zachowaj je przed ponowieniem.|Different recovery files in /root. Preserve them before retrying.',
'backup':'Nie udało się zweryfikować kopii. Sprawdź miejsce na dysku.|Backup verification failed. Check disk space.',
'usb':'Brak uprawnień USB dla nut. Sprawdź lokalne reguły udev.|USB access denied for nut. Check local udev rules.',
'apt':'Sprawdź repozytoria i stan APT. Ponów instalację.|Check repositories and APT state. Retry installation.',
'rollback':'Błąd aktualizacji. Uruchomiono wycofanie. Sprawdź wersję i usługi.|Update failed. Rollback started. Check version and services.',
'retained':'Pozostały chronione zasoby. Sprawdź ewidencję i ponów usuwanie po rozwiązaniu konfliktu.|Protected resources remain. Review ownership and retry removal after resolving conflicts.',
'remove':'Nie zakończono usuwania. Sprawdź stan pakietów, zasilanie i pliki NUT.|Removal incomplete. Check package state, power and NUT files.',
'install':'Instalacja nieukończona. Sprawdź APT, USB i usługi, następnie ponów z tymi samymi danymi.|Incomplete install. Check APT, USB and services, then retry with the same settings.',
'update':'Aktualizacja nieukończona. Sprawdź wersję i usługi.|Update incomplete. Check version and services.',
'verify':'Sprawdź pnc-web oraz pnc-guard przed ponowieniem.|Check pnc-web and pnc-guard before retrying.',
'tls':'Weryfikacja HTTPS nie powiodła się. Sprawdź certyfikat i pnc-web.|HTTPS verification failed. Check certificate and pnc-web.',
'lost':'Brak odpowiedzi SSH. Sprawdź adres i zaporę. Operacja może nadal trwać. Sprawdź stan przed ponowieniem.|No SSH reply. Check address and firewall. Operation may still be running. Check status before retrying.',
}

ACTIONS = dict(connect='Sprawdź połączenie|Test connection',check='Sprawdź zgodność|Check compatibility',
               install='Zainstaluj|Install',update='Aktualizuj|Update',remove='Odinstaluj|Uninstall')
STATE = dict(empty='Brak instalacji|Not installed',partial='Przerwana instalacja - ponów instalację|Incomplete - retry installation',
             purging='Niepełne usunięcie - ponów|Incomplete purge - retry',unknown='Nieznana wersja|Unknown version',
             removed='Usunięto PNC i zarządzany NUT. Kontrola konfliktów zakończona.|PNC and managed NUT removed. Conflict check passed.')
FIELDS = dict(host='Adres IP lub nazwa hosta PVE|PVE IP address or hostname',ssh='Port SSH|SSH port',
              user='Użytkownik SSH|SSH user',secret='Hasło SSH lub klucza|SSH password or key passphrase',
              port='Port HTTPS|HTTPS port',cidr='Dozwolona podsieć IPv4 (CIDR)|Allowed IPv4 network (CIDR)',
              admin='Hasło administratora|Administrator password',repeat='Powtórz hasło|Repeat password')


class Window:
    def __init__(self, root):
        self.root = root
        root.title(client.NAME)
        self.en = self.light = self.busy = False
        self.events = queue.Queue()
        self.fields = {k:tk.StringVar(value={'ssh':'22','user':'root','port':'8443'}.get(k,'')) for k in [*FIELDS,'key']}
        self.url = ''
        self.sized = False
        self.status = ''
        root.protocol('WM_DELETE_WINDOW',lambda: None if self.busy else root.destroy())
        self.draw()
        root.after(80,self.poll)

    def t(self,s):
        return s.split('|')[-1 if self.en else 0]

    def toggle(self,key):
        setattr(self,key,not getattr(self,key))
        if key == 'en':
            self.status = (self.url+'\nTLS SHA-256\n'+self.fingerprint) if self.url else ''
        self.draw()

    def draw(self):
        for child in self.root.winfo_children():
            child.destroy()
        bg,box,fg,accent,ink = (('#f2f6fa','white','#152334','#007868','white') if self.light else
                              ('#0a111b','#121e2d','#f2f6fc','#61ead1','#052922'))
        canvas = tk.Canvas(self.root,bg=bg,highlightthickness=0)
        bar = tk.Scrollbar(self.root,command=canvas.yview)
        bar.pack(side='right',fill='y')
        canvas.pack(fill='both',expand=True)
        canvas.configure(yscrollcommand=bar.set)
        main = tk.Frame(canvas,bg=bg,padx=18,pady=12)
        item = canvas.create_window(0,0,anchor='nw',window=main)
        canvas.bind('<Configure>',lambda e: canvas.itemconfigure(item,width=e.width))
        main.bind('<Configure>',lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        main.columnconfigure((0,1),weight=1,uniform='col')
        def label(parent,text,**kw):
            return tk.Label(parent,text=self.t(text),bg=bg,fg=fg,anchor='w',**kw)
        def button(parent,text,fn,primary=False):
            w = tk.Label(parent,text=self.t(text),bg=accent if primary else box,fg=ink if primary else fg,
                         cursor='hand2',padx=10,pady=8,takefocus=True,highlightthickness=1,
                         highlightbackground=box,highlightcolor=accent)
            for e in ('<Button-1>','<Return>','<space>'):
                w.bind(e,lambda event: None if self.busy else fn())
            return w
        header = tk.Frame(main,bg=bg)
        header.grid(row=0,columnspan=2,sticky='ew',pady=6)
        # Draw the bolt independently of the platform's installed glyphs.
        family = font.nametofont('TkDefaultFont').actual('family')
        side = max(32, round(self.root.winfo_fpixels('25p')))
        badge = tk.Canvas(header,width=side,height=side,highlightthickness=0,bg=bg)
        badge.pack(side='left',padx=(4,9))
        badge.create_polygon(0,0,34,0,34,34,0,34,fill=accent)
        badge.create_polygon(19,4,8,19,16,19,14,30,26,14,18,14,fill=ink)
        badge.scale('all',0,0,side/34,side/34)
        for text,color in [('Proxmox',fg),('NUT',accent),('Control',fg)]:
            tk.Label(header,text=text,bg=bg,fg=color,font=(family,14,'bold'),padx=0).pack(side='left')
        label(header,'1.0.5   Krzysztof Wojciechowski',font=(family,9)).pack(side='left',padx=7)
        button(header,'PL' if self.en else 'EN',lambda:self.toggle('en')).pack(side='right')
        button(header,'Ciemny|Dark' if self.light else 'Jasny|Light',lambda:self.toggle('light')).pack(side='right',padx=5)
        for i,(name,title) in enumerate(FIELDS.items()):
            row = 1+2*(i//2)+(3 if i>=4 else 0)
            label(main,title).grid(row=row,column=i%2,sticky='ew',padx=5,pady=(7,1))
            entry = tk.Entry(main,textvariable=self.fields[name],bg=box,fg=fg,insertbackground=accent,
                             relief='flat',highlightthickness=1,highlightbackground=box,highlightcolor=accent,
                             show='*' if name in ('secret','admin','repeat') else '')
            entry.grid(row=row+1,column=i%2,sticky='ew',padx=5,ipady=6)
            if self.busy:
                entry.configure(state='disabled',disabledbackground=box,disabledforeground=fg)
        button(main,'Klucz SSH...|SSH key...',self.choose).grid(row=5,column=0,sticky='ew',padx=5,pady=6)
        button(main,('x '+os.path.basename(self.fields['key'].get())[:24]) if self.fields['key'].get() else 'Bez klucza|No key',
               lambda:self.fields['key'].set('') or self.draw()).grid(row=5,column=1,sticky='ew',padx=5)
        for i,(key,text) in enumerate(ACTIONS.items()):
            button(main,text,lambda k=key:self.start(k),key=='install').grid(
                row=(6 if i<2 else 12 if i<4 else 13),column=i%2,sticky='ew',padx=5,pady=4)
        label(main,'HTTPS  -  Tylko przy instalacji|HTTPS  -  Installation only',font=(family,11,'bold')).grid(
            row=7,columnspan=2,sticky='w',padx=5,pady=(10,0))
        button(main,'Otwórz panel|Open panel',self.open).grid(row=13,column=1,sticky='ew',padx=5)
        self.log = tk.Text(main,height=7,width=52,font=(family,10),bg=box,fg=accent,relief='flat',padx=9,pady=7,wrap='char')
        self.log.grid(row=14,columnspan=2,sticky='ew',padx=5,pady=6)
        self.show(self.status or self.t('Podaj dane SSH i sprawdź połączenie.|Enter SSH credentials and test the connection.'))
        main.update_idletasks()
        width = max(main.winfo_reqwidth()+50,720)
        height = main.winfo_reqheight()+10
        self.root.minsize(min(width,620),380)
        if not self.sized:
            self.sized = True
            self.root.geometry(f'{min(width,self.root.winfo_screenwidth())}x{min(height,self.root.winfo_screenheight()-85)}')

    def show(self,text):
        self.status = text
        self.log.configure(state='normal')
        self.log.delete('1.0','end')
        self.log.insert('1.0',text)
        self.log.configure(state='disabled')
        if self.busy:
            self.log.master.master.yview_moveto(1)

    def choose(self):
        path = filedialog.askopenfilename()
        if path:
            self.fields['key'].set(path)
            self.draw()

    def open(self):
        if not self.url or self.endpoint != self.fields['host'].get():
            self.show(self.t('Najpierw sprawdź połączenie.|Test the connection first.'))
            return
        if sys.platform.startswith('linux') and getattr(sys, 'frozen', False):
            original = os.environ.pop('LD_LIBRARY_PATH', None)
            try:
                if 'LD_LIBRARY_PATH_ORIG' in os.environ:
                    os.environ['LD_LIBRARY_PATH'] = os.environ['LD_LIBRARY_PATH_ORIG']
                webbrowser.open(self.url)
            finally:
                if original is not None:
                    os.environ['LD_LIBRARY_PATH'] = original
        else:
            webbrowser.open(self.url)

    def start(self,action):
        fields = {k:v.get() for k,v in self.fields.items()}
        try:
            host = client.validate(action,fields)
        except client.Problem as exc:
            self.show(self.t(ERRORS[str(exc)]))
            return
        if action in ('remove','update'):
            warning = ('Wyłączysz ochronę i usuniesz konfigurację, kopie PNC, własne pliki odzyskiwania i zarządzany NUT. Kontynuować?|Disable protection and delete configuration, PNC backups, managed recovery files and NUT?'
                       if action=='remove' else 'Aktualizacja chwilowo restartuje usługi PNC. Kontynuować?|Update briefly restarts PNC services. Continue?')
            if not messagebox.askyesno(self.t(ACTIONS[action]),host+'\n'+self.t(warning),default='no'):
                return
        self.action = action
        self.busy = True
        self.url = self.status = ''
        self.endpoint = fields['host']
        for k in ('admin','repeat','secret'):
            self.fields[k].set('')
        if action != 'install':
            fields.pop('repeat')
            fields.pop('admin')
        self.draw()
        threading.Thread(target=self.worker,args=(action,fields),daemon=True).start()

    def worker(self,action,fields):
        def confirm(key):
            reply = queue.Queue()
            self.events.put(('trust',(key,reply)))
            return reply.get()
        try:
            result = client.run(action,fields,confirm,lambda stage:self.events.put((stage,None)))
        except client.Problem as exc:
            result = {'error':str(exc)}
        except client.paramiko.AuthenticationException:
            result = {'error':'login'}
        except Exception:
            result = {'error':'lost'}
        finally:
            fields.clear()
        self.events.put(('done',result))

    def poll(self):
        while not self.events.empty():
            kind,data = self.events.get()
            if kind == 'trust':
                key,reply = data
                reply.put(messagebox.askyesno('SSH',key+'\n\n'+self.t(
                    'Porównaj odcisk z zaufanym źródłem, np. konsolą PVE. Czy jest identyczny?|Compare with a trusted source such as the PVE console. Is it identical?'),default='no'))
            elif kind == 'done':
                self.busy = False
                if 'error' in data:
                    self.status = self.t(ERRORS.get(data['error'],ERRORS['lost']))
                else:
                    v = data['version']
                    completed = {'connect':'Połączono|Connected','check':'System zgodny|System compatible',
                                 'install':'Zainstalowano|Installed','update':'Zaktualizowano|Updated'}
                    self.status = 'OK  '+(self.t(completed[self.action])+' - ' if self.action in completed else '')+self.t(STATE.get(v, 'ProxmoxNUTControl '+v))
                    if data.get('retained'):
                        self.status += self.t('\nZachowano zmienione lub cudze pliki w /root/ |\nChanged or unowned files retained in /root/ ')+', '.join(data['retained'])
                    self.url = data.get('url','')
                    if self.url:
                        self.fingerprint = data['fingerprint']
                        self.status += '\n'+self.url+'\nTLS SHA-256\n'+data['fingerprint']+'\n'+self.t('Porównaj odcisk w przeglądarce.|Compare the fingerprint in the browser.')
                self.draw()
                self.log.master.master.yview_moveto(1)
            else:
                self.show(self.t('Łączenie SSH...|Connecting via SSH...' if kind=='ssh' else
                                 'Trwa operacja. Nie zamykaj instalatora.|Working. Keep this window open.'))
        self.root.after(80,self.poll)


if __name__ == '__main__':
    root = tk.Tk()
    window = Window(root)
    if '--smoke' in sys.argv:
        client.bundle()
        root.update()
        if root.winfo_width() < 600 or not window.log.winfo_ismapped():
            raise RuntimeError('Installer window unavailable')
        window.action = 'connect'
        window.events.put(('done',dict(version='1.0.5',url='https://127.0.0.1:8443/',fingerprint=':'.join(['AA']*32))))
        window.poll()
        for mode in ('light','en','light','en'):
            window.toggle(mode)
            root.update()
        root.destroy()
    else:
        root.mainloop()

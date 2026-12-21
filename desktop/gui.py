import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font, ttk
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
'upgrade':'Ta wersja nie wymaga aktualizacji lub jest nieobsługiwana.|Version is current or unsupported.',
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

STAGES = {
    'ssh':'Łączenie z serwerem|Connecting to server',
    'reconnect':'Ponowna weryfikacja klucza hosta|Verifying host key again',
    'upload':'Przesyłanie pakietu przez SSH|Transferring package over SSH',
    'inventory':'Wykrywanie instalacji|Detecting installation',
    'platform':'Sprawdzanie zgodności Proxmox VE|Checking Proxmox VE compatibility',
    'power':'Sprawdzanie zasilania i łączności UPS|Checking mains and UPS connectivity',
    'digest':'Weryfikacja SHA-256 i rozpakowanie|Verifying SHA-256 and extracting',
    'network':'Sprawdzanie ustawień sieci|Checking network settings',
    'conflicts':'Sprawdzanie konfliktów|Checking for conflicts',
    'backup':'Tworzenie kopii konfiguracji|Backing up configuration',
    'install':'Instalowanie pakietów i konfiguracja usług|Installing packages and configuring services',
    'update':'Aktualizowanie programu i usług|Updating application and services',
    'remove':'Usuwanie programu i zarządzanych zasobów|Removing application and managed resources',
    'cleanup':'Sprawdzanie pozostałości|Checking for remaining resources',
    'recovery':'Zapisywanie plików odzyskiwania|Saving recovery files',
    'verify':'Sprawdzanie wersji i usług|Verifying version and services',
    'tls':'Weryfikacja połączenia HTTPS|Verifying HTTPS connection',
}
TITLES = dict(check='Sprawdzanie serwera|Checking server', install='Instalacja|Installing',
              update='Aktualizacja|Updating', remove='Deinstalacja|Uninstalling')
OPEN = 'Otwórz panel|Open panel'
FINISH = 'Zakończ|Finish'
DARK = ('#0a111b','#121e2d','#f2f6fc','#abbdd0','#61ead1','#052922','#314459','#ff898d','#40232f')
LIGHT = ('#f2f6fa','#ffffff','#152334','#50647a','#007868','#ffffff','#ccd9e3','#b21d37','#ffebef')


class Window:
    def __init__(self, root):
        self.root = root
        root.title(client.NAME)
        self.family = font.nametofont('TkDefaultFont').actual('family')
        self.scale = max(0.9, root.winfo_fpixels('1i')/100)
        self.width = min(int(664*self.scale),root.winfo_screenwidth()-30)
        self.en = self.light = self.busy = self.advanced = self.keymode = self.details = False
        self.events = queue.Queue()
        self.values = {k:tk.StringVar(value=v) for k,v in dict(host='',user='root',ssh='22',
                       secret='',key='',port='8443',cidr='',admin='',repeat='').items()}
        self.page = 'login'
        self.steps = []
        self.result = {}
        self.error = ''
        root.protocol('WM_DELETE_WINDOW',self.finish)
        root.bind('<Return>',self.default)
        root.bind('<MouseWheel>',self.scroll)
        for n in (4,5):
            root.bind('<Button-%s>'%n,self.scroll)
        self.draw()
        root.after(60,self.poll)

    def t(self,s):
        return s.split('|')[-1 if self.en else 0]

    def scroll(self,event):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.num==4 or event.delta>0 else 1,'units')

    def default(self,event):
        if not self.busy and self.page in ('login','install') and isinstance(event.widget,tk.Entry):
            self.start('check' if self.page=='login' else 'install')

    def wipe(self):
        for key in ('secret','admin','repeat','key'):
            self.values[key].set('')

    def finish(self):
        if not self.busy:
            self.wipe()
            self.root.destroy()

    def toggle(self,key):
        if self.busy and key!='details':
            return
        setattr(self,key,not getattr(self,key))
        if key=='keymode':
            self.values['secret'].set('')
            self.values['key'].set('')
        self.draw()

    def label(self,parent,text,size=11,color=None,bold=False,wrap=True):
        w=tk.Label(parent,text=self.t(text),bg=parent['bg'],fg=color or self.fg,
                   anchor='w',justify='left',font=(self.family,size,'bold' if bold else 'normal'),
                   bd=0,padx=0,pady=0)
        if wrap:
            w.bind('<Configure>',lambda e:w.configure(wraplength=max(100,e.width-3)))
        return w

    def line(self,text,**options):
        w=self.label(self.card,text,**options)
        w.pack(fill='x',pady=(0,10))
        return w

    def button(self,parent,text,fn,kind='plain',enabled=True):
        colors={'primary':(self.accent,self.ink),'danger':(self.warnbg,self.red),
                'plain':(self.bg,self.fg),'link':(parent['bg'],self.accent)}
        bg,fg=colors[kind] if enabled else (self.bg,self.muted)
        w=tk.Label(parent,text=self.t(text),bg=bg,fg=fg,padx=10,pady=8 if kind=='link' else 11,
                   font=(self.family,10,'bold'),highlightthickness=1,highlightbackground=bg,
                   highlightcolor=self.accent,cursor='hand2' if enabled else 'arrow',
                   takefocus=enabled,bd=0)
        if enabled:
            for key in ('<ButtonRelease-1>','<Return>','<space>'):
                w.bind(key,lambda event:fn())
            w.bind('<Enter>',lambda event:w.configure(highlightbackground=fg))
            w.bind('<Leave>',lambda event:w.configure(highlightbackground=bg))
        else:
            w.configure(state='disabled',disabledforeground=self.muted)
        return w

    def row(self,*buttons):
        row=tk.Frame(self.card,bg=self.box)
        row.pack(fill='x',pady=(9,0))
        for i,args in enumerate(buttons):
            row.columnconfigure(i*2,weight=1,uniform='buttons')
            if i:
                row.columnconfigure(1,minsize=10)
            self.button(row,*args).grid(row=0,column=i*2,sticky='ew')
        return row

    def field(self,key,title):
        self.label(self.card,title,10,self.muted,True).pack(fill='x',pady=(5,5))
        e=tk.Entry(self.card,textvariable=self.values[key],bg=self.bg,fg=self.fg,
                   font=(self.family,12),insertbackground=self.accent,relief='flat',borderwidth=6,
                   exportselection=False,highlightthickness=1,highlightbackground=self.border,
                   highlightcolor=self.accent,show='*' if key in ('secret','admin','repeat') else '')
        e.pack(fill='x',pady=(0,9))
        if key in ('host','admin'):
            e.focus_set()

    def expand(self,key='advanced'):
        title='Ustawienia zaawansowane|Advanced settings' if key=='advanced' else 'Szczegóły diagnostyczne|Diagnostic details'
        opened=getattr(self,key)
        self.button(self.card,('-  ' if opened else '+  ')+self.t(title),
                    lambda:self.toggle(key),'link').pack(anchor='w',pady=(1,4))
        return opened

    def header(self):
        bar=tk.Frame(self.root,bg=self.box,padx=18,pady=14)
        bar.pack(fill='x')
        side=round(36*self.scale)
        badge=tk.Canvas(bar,width=side,height=side,bg=self.box,highlightthickness=0)
        badge.pack(side='left',padx=(0,9))
        badge.create_polygon(0,0,34,0,34,34,0,34,fill=self.accent)
        badge.create_polygon(19,4,8,19,16,19,14,30,26,14,18,14,fill=self.ink)
        badge.scale('all',0,0,side/34,side/34)
        brand=tk.Frame(bar,bg=self.box)
        brand.pack(side='left')
        for i,text in enumerate(('Proxmox','NUT','Control')):
            self.label(brand,text,13,self.accent if i==1 else self.fg,True,False).grid(row=0,column=i)
        self.label(brand,'Krzysztof Wojciechowski',9,self.muted,wrap=False).grid(row=1,columnspan=3,sticky='w')
        for key,text in [('en','PL' if self.en else 'EN'),('light','Ciemny|Dark' if self.light else 'Jasny|Light')]:
            self.button(bar,text,lambda k=key:self.toggle(k),enabled=not self.busy).pack(side='right',padx=(6,0))
        self.label(bar,'1.0.5',10,self.muted,wrap=False).pack(side='right',padx=6)

    def draw(self):
        for w in self.root.winfo_children():
            w.destroy()
        (self.bg,self.box,self.fg,self.muted,self.accent,self.ink,self.border,
         self.red,self.warnbg)=LIGHT if self.light else DARK
        self.root.configure(bg=self.bg)
        self.header()
        self.canvas=tk.Canvas(self.root,bg=self.bg,highlightthickness=0)
        bar=tk.Scrollbar(self.root,command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(fill='both',expand=True)
        self.body=tk.Frame(self.canvas,bg=self.bg,padx=22,pady=20)
        item=self.canvas.create_window(0,0,anchor='nw',window=self.body,width=self.width)
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(item,width=e.width))
        self.body.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.card=tk.Frame(self.body,bg=self.box,padx=22,pady=18,highlightthickness=1,highlightbackground=self.border)
        self.card.pack(fill='x')
        getattr(self,'page_'+self.page)()
        self.body.update_idletasks()
        header=self.root.winfo_children()[0].winfo_reqheight()
        limit=self.root.winfo_screenheight()-100
        height=min(limit,self.body.winfo_reqheight()+header+3)
        if self.body.winfo_reqheight()+header>limit:
            bar.pack(side='right',fill='y',before=self.canvas)
        self.root.geometry(f'{self.width}x{height}')
        self.root.resizable(False,False)

    def title(self,s):
        self.line(s,size=17,bold=True)

    def error_line(self):
        if self.error:
            self.line(ERRORS.get(self.error,ERRORS['lost']),color=self.red)

    def choose(self):
        name=filedialog.askopenfilename(parent=self.root,title=self.t('Wybierz klucz SSH|Select SSH key'))
        if name:
            self.values['key'].set(name)
            self.draw()

    def page_login(self):
        self.title('Połącz z Proxmox VE|Connect to Proxmox VE')
        self.field('host','Adres IP Proxmoxa|Proxmox IP address')
        self.field('user','Użytkownik|User')
        self.field('secret','Hasło klucza (jeśli wymagane)|Key passphrase (if needed)' if self.keymode else 'Hasło|Password')
        if self.expand():
            self.field('ssh','Port SSH|SSH port')
            self.line('Metoda logowania|Sign-in method',size=10,color=self.muted,bold=True)
            self.row(('Hasło|Password',lambda:None if not self.keymode else self.toggle('keymode'),
                      'plain' if self.keymode else 'primary'),
                     ('Klucz SSH|SSH key',lambda:self.toggle('keymode') if not self.keymode else None,
                      'primary' if self.keymode else 'plain'))
            if self.keymode:
                name=os.path.basename(self.values['key'].get())
                self.row(((name[:40] if name else 'Wybierz plik klucza|Choose key file'),self.choose))
        self.error_line()
        self.row(('Dalej|Next',lambda:self.start('check'),'primary'))

    def page_install(self):
        self.title('Zainstaluj program|Install application')
        self.line('Serwer jest zgodny.|The server is compatible.',color=self.accent,bold=True)
        if self.result['version']=='partial':
            self.line('Wznów instalację z poprzednimi ustawieniami.|Resume installation with the original settings.')
        self.field('admin','Hasło do panelu|Panel password')
        self.field('repeat','Powtórz hasło|Repeat password')
        if self.expand():
            self.field('port','Port HTTPS|HTTPS port')
            self.field('cidr','Dozwolona podsieć IPv4 (CIDR)|Allowed IPv4 network (CIDR)')
            if not self.result.get('cidr'):
                self.line('Wybierz podsieć obejmującą ten komputer.|Choose a network that includes this computer.',color=self.muted)
            self.line(self.t('Adres komputera|Computer address')+'  '+self.result.get('source',''),size=10,color=self.muted)
        self.error_line()
        self.row(('Zainstaluj|Install',lambda:self.start('install'),'primary'))
        if self.result['version']=='partial':
            self.row(('Odinstaluj|Uninstall',lambda:self.start('remove'),'danger'))

    def page_existing(self):
        v=self.result['version']
        if v=='purging':
            self.title('Dokończ deinstalację|Finish removal')
            self.row(('Ponów usuwanie|Retry removal',lambda:self.start('remove'),'danger'),(FINISH,self.finish))
            return
        self.title('Zarządzaj programem|Manage application')
        self.line(self.t('Zainstalowana wersja|Installed version')+': '+v)
        self.line('Dostępna wersja: 1.0.5|Available version: 1.0.5')
        upgrade=self.result.get('upgrade',False)
        if v=='1.0.5':
            self.line('Dostępna poprawka tej samej wersji.|An update for this version is available.' if upgrade else
                      'Masz aktualną wersję.|You have the current version.',color=self.accent)
        elif not upgrade:
            self.line(ERRORS['upgrade'],color=self.muted)
        self.row(('Aktualizuj|Update',lambda:self.start('update'),'primary',upgrade),
                 ('Odinstaluj|Uninstall',lambda:self.start('remove'),'danger',v in ('1.0.4','1.0.5')))
        self.row((OPEN,self.open,'plain',bool(self.result.get('url'))),(FINISH,self.finish))

    def diagnostics(self):
        if self.expand('details'):
            self.line(self.values['host'].get()+'  /  TCP '+self.values['ssh'].get(),color=self.muted,size=10)
            for step in self.steps:
                self.line(STAGES[step],size=10)
            if self.error:
                self.line(self.t('Kod|Code')+'  '+self.error,size=10,color=self.red)

    def page_work(self):
        self.title(TITLES[self.action])
        self.line(STAGES[self.steps[-1]],color=self.accent,bold=True)
        bar=ttk.Progressbar(self.card,mode='indeterminate')
        bar.pack(fill='x',pady=(6,20))
        bar.start(16)
        self.line('Pozostaw okno otwarte do zakończenia operacji.|Keep this window open until the operation finishes.',color=self.muted)
        self.diagnostics()

    def page_failed(self):
        self.title('Nie zakończono operacji|Operation incomplete')
        self.error_line()
        self.diagnostics()
        self.row(('Sprawdź stan ponownie|Recheck status',lambda:self.start('check'),'primary'),(FINISH,self.finish))

    def page_done(self):
        left=self.result.get('retained',[])
        if self.result['version']=='removed':
            if left:
                self.title('Program usunięto. Sprawdź pozostałości.|Application removed. Review remaining files.')
                self.line('Zachowano zmienione lub niezarządzane pliki.|Changed or unmanaged files were retained.',color=self.red)
                for path in left:
                    self.line('/root/'+path,size=10)
            else:
                self.title('Deinstalacja zakończona|Uninstall complete')
                self.line('Program i zarządzane zasoby zostały usunięte.|Application and managed resources removed.')
            self.row((FINISH,self.finish,'primary'))
            return
        self.title('Operacja zakończona pomyślnie|Operation completed successfully')
        self.line(client.NAME,color=self.accent,bold=True)
        self.line(self.result['url'],size=13,bold=True)
        self.line('Odcisk SHA-256 certyfikatu TLS|TLS certificate SHA-256 fingerprint',color=self.muted)
        self.fingerprint(self.card,self.result['fingerprint'])
        self.line('Porównaj odcisk z certyfikatem w przeglądarce.|Compare the fingerprint with the certificate in your browser.',size=10,color=self.muted)
        self.row((OPEN,self.open,'primary'),(FINISH,self.finish))

    def fingerprint(self,parent,value):
        # Group at byte boundaries only. SSH uses a single base64 string.
        if value.count(':')==31:
            value=value[:48]+'\n'+value[48:]
        label=tk.Label(parent,text=value,bg=self.bg,fg=self.accent,padx=8,pady=12,
                       font='TkFixedFont',anchor='w',justify='left')
        label.pack(fill='x',pady=(0,12))
        label.bind('<Configure>',lambda e:label.configure(wraplength=max(100,e.width-20)))

    def open(self):
        url=self.result.get('url')
        if not url:
            return
        if sys.platform.startswith('linux') and getattr(sys, 'frozen', False):
            original = os.environ.pop('LD_LIBRARY_PATH', None)
            try:
                if 'LD_LIBRARY_PATH_ORIG' in os.environ:
                    os.environ['LD_LIBRARY_PATH'] = os.environ['LD_LIBRARY_PATH_ORIG']
                webbrowser.open(url)
            finally:
                if original is not None:
                    os.environ['LD_LIBRARY_PATH'] = original
        else:
            webbrowser.open(url)

    def ask(self,kind,identity):
        dialog=tk.Toplevel(self.root)
        dialog.transient(self.root)
        dialog.title(client.NAME)
        dialog.configure(bg=self.box)
        area=tk.Frame(dialog,bg=self.box,padx=24,pady=20)
        area.pack(fill='both',expand=True)
        title,body={
          'trust':('Potwierdź tożsamość serwera|Verify server identity',
                   'Porównaj ten odcisk SHA-256 klucza SSH z odciskiem z konsoli Proxmoxa lub od administratora. Czy są identyczne?|Compare this SSH SHA-256 fingerprint with the one from the Proxmox console or your administrator. Do they match?'),
          'update':('Zaktualizować program?|Update application?',
                    'Powstanie kopia konfiguracji. Usługi programu zostaną na krótko uruchomione ponownie. Kontynuować?|A configuration backup will be created. Application services will briefly restart. Continue?'),
          'remove':('Odinstalować program?|Uninstall application?',
                    'Ochrona zostanie wyłączona. Usuniemy konfigurację, kopie programu, zarządzane pliki odzyskiwania i NUT. Zabezpiecz dane poza hostem. Kontynuować?|Protection will stop. Configuration, local backups, managed recovery files and NUT will be removed. Back up off-host first. Continue?')
        }[kind]
        self.label(area,title,15,bold=True).pack(fill='x',pady=(0,10))
        name,_,fp=identity.partition('\n')
        self.label(area,name,11,self.muted).pack(fill='x',pady=(0,12))
        if fp:
            self.fingerprint(area,fp)
        self.label(area,body).pack(fill='x',pady=(0,16))
        row=tk.Frame(area,bg=self.box)
        row.pack(fill='x')
        answer=False
        def close(value=False):
            nonlocal answer
            answer=value
            dialog.destroy()
        for i,text in enumerate(('Nie|No','Tak|Yes')):
            row.columnconfigure(i,weight=1,uniform='answers')
            btn=self.button(row,text,lambda yes=bool(i):close(yes),
                            ('danger' if kind=='remove' else 'primary') if i else 'plain')
            btn.grid(row=0,column=i,padx=(8 if i else 0,0),sticky='ew')
            if not i:
                btn.focus_set()
        dialog.bind('<Escape>',lambda e:close())
        dialog.protocol('WM_DELETE_WINDOW',close)
        width=self.width-36
        dialog.geometry(f'{width}x400')
        dialog.update_idletasks()
        height=area.winfo_reqheight()
        dialog.geometry(f'{width}x{height}+{max(0,self.root.winfo_rootx()+18)}+{max(0,self.root.winfo_rooty()+(self.root.winfo_height()-height)//2)}')
        dialog.resizable(False,False)
        if not dialog.winfo_viewable():
            dialog.wait_visibility()
        dialog.grab_set()
        self.root.wait_window(dialog)
        return answer

    def start(self,action):
        if self.busy:
            return
        if action=='update' and not self.result.get('upgrade'):
            return
        fields={k:v.get() for k,v in self.values.items()}
        try:
            if self.keymode and not fields['key']:
                raise client.Problem('key')
            client.validate(action,fields)
        except client.Problem as exc:
            self.error=str(exc)
            if self.error in ('port','cidr','key'):
                self.advanced=True
            self.draw()
            return
        if action in ('remove','update') and not self.ask(action,fields['host']):
            return
        if action!='install':
            fields.pop('admin')
            fields.pop('repeat')
        self.values['admin'].set('')
        self.values['repeat'].set('')
        self.error=''
        self.action=action
        self.busy=True
        self.details=False
        self.page='work'
        self.steps=['ssh']
        self.draw()
        threading.Thread(target=self.worker,args=(action,fields),daemon=True).start()

    def worker(self,action,fields):
        def confirm(key):
            reply=queue.Queue()
            self.events.put(('trust',(key,reply)))
            return reply.get()
        try:
            result=client.run(action,fields,confirm,lambda stage:self.events.put(('stage',stage)))
        except client.Problem as exc:
            result={'error':str(exc)}
        except client.paramiko.AuthenticationException:
            result={'error':'login'}
        except Exception:
            result={'error':'lost'}
        finally:
            fields.clear()
        self.events.put(('done',result))

    def complete(self,data):
        self.result=data
        self.busy=self.details=self.advanced=False
        self.error=data.get('error','')
        if self.error:
            if self.error in ('login','key','changed','cancel') or self.action=='check':
                self.page='login'
                if self.error in ('login','key','changed','cancel'):
                    self.values['secret'].set('')
                self.advanced=self.keymode or self.values['ssh'].get()!='22'
            elif self.error in ('port','cidr','address') and self.action=='install':
                self.page='install'
                self.result=self.install_info
                self.advanced=True
            else:
                self.page='failed'
        elif self.action!='check':
            self.wipe()
            self.page='done'
        elif data['version'] in ('empty','partial'):
            self.install_info=data
            self.page='install'
            self.values['cidr'].set(data.get('cidr',''))
            self.advanced=not data.get('cidr')
        else:
            self.page='existing'
        self.draw()

    def poll(self):
        while not self.events.empty():
            kind,data=self.events.get()
            if kind=='trust':
                key,reply=data
                reply.put(self.ask('trust',key))
            elif kind=='done':
                self.complete(data)
            elif data in STAGES and self.steps[-1]!=data:
                self.steps.append(data)
                self.draw()
        self.root.after(80,self.poll)


if __name__=='__main__':
    root=tk.Tk()
    window=Window(root)
    if '--smoke' in sys.argv:
        client.bundle()
        root.update()
        if not window.card.winfo_ismapped():
            raise RuntimeError('Installer window unavailable')
        for setting in ('advanced','keymode','light','en'):
            window.toggle(setting)
            root.update()
        window.action='check'
        window.complete(dict(version='empty',cidr='',source='10.0.0.1'))
        window.complete(dict(version='1.0.5',upgrade=False,url='https://127.0.0.1:8443/'))
        window.start('update')
        assert not window.busy
        window.action='install'
        window.complete(dict(version='1.0.5',url='https://127.0.0.1:8443/',fingerprint=':'.join(['AA']*32)))
        root.update()
        window.finish()
    else:
        root.mainloop()

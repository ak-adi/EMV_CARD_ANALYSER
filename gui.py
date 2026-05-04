import os
import getpass
import datetime
import customtkinter as ctk
import tkinter.messagebox as msgbox
from smartcard.System import readers
from smartcard.CardMonitoring import CardMonitor, CardObserver
from emv_reader import extract_card_data

class GUIObserver(CardObserver):
    def __init__(self, app):
        self.app = app
        
    def update(self, observable, actions):
        (addedcards, removedcards) = actions
        
        if not hasattr(self.app, 'reader_var'):
            return
            
        selected_reader_name = self.app.reader_var.get()
        if not selected_reader_name or selected_reader_name == "No readers found":
            return
            
        for card in addedcards:
            if str(card.reader) == selected_reader_name:
                # [DEBUG] User tapped the card
                print(f"[DEBUG] Card tapped on reader: {selected_reader_name}")
                self.app.update_status("Card detected. Reading...")
                # Extract data
                card_data = extract_card_data(card)
                self.app.display_data(card_data)
                
        for card in removedcards:
            if str(card.reader) == selected_reader_name:
                # [DEBUG] User removed the card
                print(f"[DEBUG] Card removed from reader: {selected_reader_name}")
                self.app.update_status("Waiting for card...")
                self.app.clear_data()

class EMVDashboard(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("EMV Card Analyzer")
        self.geometry("900x500")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        self.current_user = getpass.getuser()
        os.makedirs("Logs", exist_ok=True)
        
        self.setup_login_ui()
        
        # Reader monitor
        self.cardmonitor = CardMonitor()
        self.cardobserver = GUIObserver(self)
        self.cardmonitor.addObserver(self.cardobserver)
        
    def setup_login_ui(self):
        self.login_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.login_frame.pack(fill="both", expand=True)
        
        welcome_lbl = ctk.CTkLabel(self.login_frame, text=f"Welcome, {self.current_user}", font=ctk.CTkFont(size=32, weight="bold"))
        welcome_lbl.pack(pady=(120, 10))
        
        date_lbl = ctk.CTkLabel(self.login_frame, text=f"Date: {datetime.date.today().strftime('%d-%m-%Y')}", font=ctk.CTkFont(size=18))
        date_lbl.pack(pady=10)
        
        login_btn = ctk.CTkButton(self.login_frame, text="Login to Analyzer", font=ctk.CTkFont(size=16), height=50, width=200, command=self.show_dashboard)
        login_btn.pack(pady=30)
        
    def show_dashboard(self):
        self.login_frame.pack_forget()
        self.setup_dashboard_ui()
        self.refresh_readers()

    def setup_dashboard_ui(self):
        # Main container for horizontal layout
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Left Frame (Reader + Dashboard)
        self.left_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.left_frame.pack(side="left", fill="both", expand=True)
        
        # Right Frame (Validation)
        self.right_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.right_frame.pack(side="right", fill="both", expand=True)
        
        # Header
        self.header = ctk.CTkLabel(self.left_frame, text="EMV Card Analyzer", font=ctk.CTkFont(size=28, weight="bold"))
        self.header.pack(pady=20)
        
        # Reader Selection
        self.reader_frame = ctk.CTkFrame(self.left_frame)
        self.reader_frame.pack(pady=10, padx=20, fill="x")
        
        self.reader_label = ctk.CTkLabel(self.reader_frame, text="Select Reader:", font=ctk.CTkFont(size=14))
        self.reader_label.pack(side="left", padx=10, pady=10)
        
        self.reader_var = ctk.StringVar(value="Select a reader")
        self.reader_dropdown = ctk.CTkOptionMenu(self.reader_frame, variable=self.reader_var, values=[], command=self.on_reader_select)
        self.reader_dropdown.pack(side="left", padx=10, pady=10, fill="x", expand=True)
        
        self.refresh_btn = ctk.CTkButton(self.reader_frame, text="Refresh", width=80, command=self.refresh_readers)
        self.refresh_btn.pack(side="right", padx=10, pady=10)
        
        # Status Bar
        self.status_label = ctk.CTkLabel(self.left_frame, text="Status: Waiting for reader...", font=ctk.CTkFont(size=14, slant="italic"), text_color="#FFD700")
        self.status_label.pack(pady=10)
        
        # Dashboard Cards
        self.dashboard_frame = ctk.CTkFrame(self.left_frame)
        self.dashboard_frame.pack(pady=20, padx=20, fill="both", expand=True)
        
        self.fields = {}
        fields_layout = [
            ("Scheme", "Waiting..."),
            ("PAN", "**** **** **** ****"),
            ("Expiry", "MM/YY"),
            ("Name", "Waiting...")
        ]
        
        for i, (label_text, placeholder) in enumerate(fields_layout):
            row_frame = ctk.CTkFrame(self.dashboard_frame, fg_color="transparent")
            row_frame.pack(fill="x", pady=10, padx=20)
            
            lbl = ctk.CTkLabel(row_frame, text=f"{label_text}:", font=ctk.CTkFont(size=16, weight="bold"), width=120, anchor="w")
            lbl.pack(side="left")
            
            val = ctk.CTkLabel(row_frame, text=placeholder, font=ctk.CTkFont(size=20, family="Consolas"), text_color="#00FFFF", anchor="w")
            val.pack(side="left", padx=20)
            
            self.fields[label_text] = val
            
        # Validation Box (in right_frame)
        self.verify_frame = ctk.CTkFrame(self.right_frame)
        self.verify_frame.pack(pady=20, padx=20, fill="both", expand=True)
        
        verify_title = ctk.CTkLabel(self.verify_frame, text="Match with Physical Data", font=ctk.CTkFont(size=18, weight="bold"))
        verify_title.pack(pady=20)
        
        # PAN Input Area
        pan_container = ctk.CTkFrame(self.verify_frame, fg_color="transparent")
        pan_container.pack(fill="x", pady=10, padx=20)
        
        pan_label = ctk.CTkLabel(pan_container, text="Enter PAN Number:", font=ctk.CTkFont(size=14), anchor="w")
        pan_label.pack(fill="x")
        
        self.pan_entry = ctk.CTkEntry(pan_container, placeholder_text="PAN Number", height=40)
        self.pan_entry.pack(fill="x", pady=5)
        self.pan_entry.bind("<Return>", self.on_pan_enter)
        
        # Expiry Input Area
        expiry_container = ctk.CTkFrame(self.verify_frame, fg_color="transparent")
        expiry_container.pack(fill="x", pady=10, padx=20)
        
        expiry_label = ctk.CTkLabel(expiry_container, text="Enter Expiry Date:", font=ctk.CTkFont(size=14), anchor="w")
        expiry_label.pack(fill="x")
        
        self.expiry_entry = ctk.CTkEntry(expiry_container, placeholder_text="Expiry Date", height=40)
        self.expiry_entry.pack(fill="x", pady=5)
        self.expiry_entry.bind("<Return>", self.on_expiry_enter)
        
        self.verify_btn = ctk.CTkButton(self.verify_frame, text="Verify", height=40, command=self.verify_data)
        self.verify_btn.pack(pady=30)
            
    def on_reader_select(self, choice):
        # [DEBUG] Selecting the reader
        print(f"[DEBUG] Reader selected: {choice}")
        
    def on_pan_enter(self, event):
        # [DEBUG] Typing the card number and pressing enter
        print(f"[DEBUG] Entered card number and pressed enter: {self.pan_entry.get()}")
        self.expiry_entry.focus()
        
    def on_expiry_enter(self, event):
        # [DEBUG] Entering the expiry date and pressing enter
        print(f"[DEBUG] Entered expiry date and pressed enter: {self.expiry_entry.get()}")
        self.verify_data()

    def refresh_readers(self):
        try:
            available_readers = [str(r) for r in readers()]
            if available_readers:
                if hasattr(self, 'reader_dropdown'):
                    self.reader_dropdown.configure(values=available_readers)
                    self.reader_var.set(available_readers[0])
                    self.update_status("Waiting for card...")
            else:
                if hasattr(self, 'reader_dropdown'):
                    self.reader_dropdown.configure(values=["No readers found"])
                    self.reader_var.set("No readers found")
                    self.update_status("No readers available.")
        except Exception as e:
            if hasattr(self, 'status_label'):
                self.update_status(f"Error loading readers: {e}")
            
    def update_status(self, msg):
        if hasattr(self, 'status_label'):
            self.after(0, lambda: self.status_label.configure(text=f"Status: {msg}"))
        
    def display_data(self, card_data):
        if not hasattr(self, 'fields'):
            return
        def update():
            self.fields["Scheme"].configure(text=card_data.get("Scheme", "Unknown"))
            self.fields["PAN"].configure(text=card_data.get("PAN", "Not Found"))
            self.fields["Expiry"].configure(text=card_data.get("Expiry", "Not Found"))
            self.fields["Name"].configure(text=card_data.get("Name", "Not Found"))
            self.status_label.configure(text="Status: Read Successful")
            self.pan_entry.focus()
        self.after(0, update)

    def clear_data(self):
        if not hasattr(self, 'fields'):
            return
        def clear():
            self.fields["Scheme"].configure(text="Waiting...")
            self.fields["PAN"].configure(text="**** **** **** ****")
            self.fields["Expiry"].configure(text="MM/YY")
            self.fields["Name"].configure(text="Waiting...")
            self.pan_entry.delete(0, 'end')
            self.expiry_entry.delete(0, 'end')
        self.after(0, clear)
        
    def log_verification(self, pan, status):
        # Mask PAN
        masked_pan = pan
        if len(pan) >= 8:
            masked_pan = pan[:4] + "*" * (len(pan)-8) + pan[-4:]
            
        today_date = datetime.date.today().strftime("%d-%m-%Y")
        current_time = datetime.datetime.now().strftime("%H:%M:%S")
        log_file_path = os.path.join("Logs", f"{today_date}.log")
        
        file_exists = os.path.exists(log_file_path)
        log_line = f"{current_time}   |   {self.current_user}   |   {today_date}   |   {masked_pan}   |   {status}\n"
         
        try:
            with open(log_file_path, "a") as f:
                if not file_exists:
                    f.write("Time   |   Username   |   Date   |   MaskedPAN   |   Status\n")
                f.write(log_line)
        except Exception as e:
            print(f"[ERROR] Failed to write to log file: {e}")

    def verify_data(self):
        # [DEBUG] Entering the expiry date and enter the verify button
        print("[DEBUG] Verify button clicked to match data.")
        
        entered_pan = self.pan_entry.get().replace(" ", "").strip()
        entered_expiry = self.expiry_entry.get().replace(" ", "").strip()
        
        actual_pan = self.fields["PAN"].cget("text").replace(" ", "").strip()
        actual_expiry = self.fields["Expiry"].cget("text").replace(" ", "").strip()
        
        if actual_pan == "****************" or actual_pan == "NotFound" or actual_pan == "****" or actual_pan == "**** **** **** ****":
            msgbox.showwarning("Warning", "Please wait for a card to be read first.")
            self.pan_entry.focus()
            return

        pan_matched = (entered_pan == actual_pan)
        expiry_matched = (entered_expiry == actual_expiry)

        if pan_matched and expiry_matched:
            status = "The Pan no. and Expiry date is matched"
            print("[DEBUG] Verification result: MATCHED")
            msgbox.showinfo("Result", status)
        elif pan_matched and not expiry_matched:
            status = "The Expiry date is incorrect"
            print(f"[DEBUG] Verification result: NOT MATCHED ({status})")
            msgbox.showerror("Result", status)
        elif not pan_matched and expiry_matched:
            status = "The Pan no. is incorrect"
            print(f"[DEBUG] Verification result: NOT MATCHED ({status})")
            msgbox.showerror("Result", status)
        else:
            status = "The Pan no. and Expiry date is incorrect"
            print(f"[DEBUG] Verification result: NOT MATCHED ({status})")
            msgbox.showerror("Result", status)
            
        # Log to file
        self.log_verification(actual_pan, status)
            
        self.pan_entry.delete(0, 'end')
        self.expiry_entry.delete(0, 'end')
        self.pan_entry.focus()
            
    def on_closing(self):
        self.cardmonitor.deleteObserver(self.cardobserver)
        self.destroy()

if __name__ == "__main__":
    app = EMVDashboard()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()


import customtkinter as ctk
from smartcard.System import readers
from smartcard.CardMonitoring import CardMonitor, CardObserver
from emv_reader import extract_card_data

class GUIObserver(CardObserver):
    def __init__(self, app):
        self.app = app
        
    def update(self, observable, actions):
        (addedcards, removedcards) = actions
        
        selected_reader_name = self.app.reader_var.get()
        if not selected_reader_name or selected_reader_name == "No readers found":
            return
            
        for card in addedcards:
            if str(card.reader) == selected_reader_name:
                self.app.update_status("Card detected. Reading...")
                # Extract data
                card_data = extract_card_data(card)
                self.app.display_data(card_data)
                
        for card in removedcards:
            if str(card.reader) == selected_reader_name:
                self.app.update_status("Waiting for card...")
                self.app.clear_data()

class EMVDashboard(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("EMV Card Analyzer")
        self.geometry("600x500")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        self.setup_ui()
        self.refresh_readers()
        
        # Reader monitor
        self.cardmonitor = CardMonitor()
        self.cardobserver = GUIObserver(self)
        self.cardmonitor.addObserver(self.cardobserver)
        
    def setup_ui(self):
        # Header
        self.header = ctk.CTkLabel(self, text="EMV Card Analyzer", font=ctk.CTkFont(size=28, weight="bold"))
        self.header.pack(pady=20)
        
        # Reader Selection
        self.reader_frame = ctk.CTkFrame(self)
        self.reader_frame.pack(pady=10, padx=20, fill="x")
        
        self.reader_label = ctk.CTkLabel(self.reader_frame, text="Select Reader:", font=ctk.CTkFont(size=14))
        self.reader_label.pack(side="left", padx=10, pady=10)
        
        self.reader_var = ctk.StringVar(value="Select a reader")
        self.reader_dropdown = ctk.CTkOptionMenu(self.reader_frame, variable=self.reader_var, values=[])
        self.reader_dropdown.pack(side="left", padx=10, pady=10, fill="x", expand=True)
        
        self.refresh_btn = ctk.CTkButton(self.reader_frame, text="Refresh", width=80, command=self.refresh_readers)
        self.refresh_btn.pack(side="right", padx=10, pady=10)
        
        # Status Bar
        self.status_label = ctk.CTkLabel(self, text="Status: Waiting for reader...", font=ctk.CTkFont(size=14, slant="italic"), text_color="#FFD700")
        self.status_label.pack(pady=10)
        
        # Dashboard Cards
        self.dashboard_frame = ctk.CTkFrame(self)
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
            row_frame.pack(fill="x", pady=15, padx=20)
            
            lbl = ctk.CTkLabel(row_frame, text=f"{label_text}:", font=ctk.CTkFont(size=16, weight="bold"), width=120, anchor="w")
            lbl.pack(side="left")
            
            val = ctk.CTkLabel(row_frame, text=placeholder, font=ctk.CTkFont(size=20, family="Consolas"), text_color="#00FFFF", anchor="w")
            val.pack(side="left", padx=20)
            
            self.fields[label_text] = val
            
    def refresh_readers(self):
        try:
            available_readers = [str(r) for r in readers()]
            if available_readers:
                self.reader_dropdown.configure(values=available_readers)
                self.reader_var.set(available_readers[0])
                self.update_status("Waiting for card...")
            else:
                self.reader_dropdown.configure(values=["No readers found"])
                self.reader_var.set("No readers found")
                self.update_status("No readers available.")
        except Exception as e:
            self.update_status(f"Error loading readers: {e}")
            
    def update_status(self, msg):
        self.after(0, lambda: self.status_label.configure(text=f"Status: {msg}"))
        
    def display_data(self, card_data):
        def update():
            self.fields["Scheme"].configure(text=card_data.get("Scheme", "Unknown"))
            self.fields["PAN"].configure(text=card_data.get("PAN", "Not Found"))
            self.fields["Expiry"].configure(text=card_data.get("Expiry", "Not Found"))
            self.fields["Name"].configure(text=card_data.get("Name", "Not Found"))
            self.status_label.configure(text="Status: Read Successful")
        self.after(0, update)

    def clear_data(self):
        def clear():
            self.fields["Scheme"].configure(text="Waiting...")
            self.fields["PAN"].configure(text="**** **** **** ****")
            self.fields["Expiry"].configure(text="MM/YY")
            self.fields["Name"].configure(text="Waiting...")
        self.after(0, clear)
        
    def on_closing(self):
        self.cardmonitor.deleteObserver(self.cardobserver)
        self.destroy()

if __name__ == "__main__":
    app = EMVDashboard()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()

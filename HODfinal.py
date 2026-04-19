import os
import re
import csv
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps, ImageFilter, ImageTk
from pdf2image import convert_from_path
import pytesseract
from PyPDF2 import PdfReader, PdfWriter

# ================= CONFIG =================
POPPLER_PATH = r"E:\Python_Projects\poppler-25.11.0-0\poppler-25.11.0\Library\bin"
TESSERACT_PATH = r"E:\Python_Projects\Tesseract-OCR\tesseract.exe"
DPI = 150

OUTPUT_FOLDER = None
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

# ================= OCR =================
def normalize_ocr(text):
    text = text.upper()
    for a, b in {
        "O":"0","I":"1","L":"1","S":"5","B":"8",
        "D N":"DN","I N":"IN","1 N":"IN","L N":"IN",
        "C N":"CN","2OO":"200"
    }.items():
        text = text.replace(a,b)
    return re.sub(r"[^A-Z0-9]", "", text)

def ocr_page(img):
    out=[]
    try:
        out.append(pytesseract.image_to_string(img, config="--oem 3 --psm 6"))
        g = ImageOps.autocontrast(img.convert("L")).filter(ImageFilter.SHARPEN)
        out.append(pytesseract.image_to_string(g, config="--oem 3 --psm 6"))
    except:
        pass
    return normalize_ocr("".join(out))

DN_PATTERN = re.compile(r"(ADG|WRG|MNG|AAG|DUG)\d{2,6}DN\d{5,10}")
IN_PATTERN = re.compile(r"(ADG|WRG|MNG|AAG|DUG)\d{2,6}(IN|1N|LN)\d{7}")
CN_PATTERN = re.compile(r"(ADG|WRG|MNG|AAG|DUG)\d{2,6}CN\d{5,10}")

def detect_doc(text):
    for p in (DN_PATTERN, IN_PATTERN, CN_PATTERN):
        m = p.search(text)
        if m:
            return m.group(0).replace("1N","IN").replace("LN","IN")
    m = re.search(r"200\d{6,9}", text)
    return m.group(0) if m else ""

def detect_customer(text):
    t = text.replace("O","0").replace("I","1").replace("L","1")
    for n in re.findall(r"\d{10}", t):
        if n.startswith("100"):
            return n
    return ""

def accuracy(a, b):
    if not a or not b:
        return 0
    match = sum(1 for x,y in zip(a,b) if x==y)
    return int(match / max(len(a),len(b)) * 100)

# ================= GUI =================
class DNReviewViewer:
    def __init__(self):
        self.pages = []
        self.index = 0
        self.zoom = 100
        self.reader = None

        self.root = tk.Tk()
        self.root.title("Document Review Viewer")
        self.root.geometry("1600x950")

        self.build_ui()

        # KEY BINDINGS
        self.root.bind("<Return>", lambda e: self.next())
        self.root.bind("<Delete>", lambda e: self.delete())

        self.root.mainloop()

    # ---------- UI ----------
    def build_ui(self):
        top = tk.Frame(self.root)
        top.pack(fill="x")

        tk.Button(top, text="Select PDF", command=self.load_pdf).pack(side="left", padx=10)
        tk.Button(top, text="Change Save Folder", command=self.change_folder).pack(side="left", padx=10)

        self.path_lbl = tk.Label(top, text="Save Location: NOT SELECTED", fg="red")
        self.path_lbl.pack(side="left", padx=10)

        self.page_count_lbl = tk.Label(top, text="Page: 0 / 0", fg="blue")
        self.page_count_lbl.pack(side="left", padx=10)

        tk.Frame(top).pack(side="left", expand=True)
        tk.Button(top, text="Reset", command=self.reset_app).pack(side="right", padx=10)

        # Canvas
        left = tk.Frame(self.root)
        left.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(left, bg="grey")
        vs = tk.Scrollbar(left, orient="vertical", command=self.canvas.yview)
        hs = tk.Scrollbar(left, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.img_id = self.canvas.create_image(0,0,anchor="center")

        # Right panel
        right = tk.Frame(self.root, width=420)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        tk.Label(right, text="Delivery Note").pack(anchor="w", padx=10, pady=(20,0))
        self.doc_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.doc_var, width=48).pack(padx=10)
        self.doc_acc = tk.Label(right, text="Accuracy: 0%", fg="green")
        self.doc_acc.pack(anchor="w", padx=10)

        tk.Label(right, text="Customer Code").pack(anchor="w", padx=10)
        self.cust_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.cust_var, width=48).pack(padx=10)
        self.cust_acc = tk.Label(right, text="Accuracy: 0%", fg="green")
        self.cust_acc.pack(anchor="w", padx=10)

        nav = tk.Frame(right)
        nav.pack(pady=10)
        ttk.Button(nav, text="◀ Previous", command=self.prev).pack(side="left", padx=5)
        ttk.Button(nav, text="Next ▶", command=self.next).pack(side="left", padx=5)
        ttk.Button(nav, text="Delete Page", command=self.delete).pack(side="left", padx=5)

        zoomf = tk.Frame(right)
        zoomf.pack(pady=5)
        ttk.Button(zoomf, text="Zoom +", command=self.zoom_in).pack(side="left", padx=5)
        ttk.Button(zoomf, text="Zoom -", command=self.zoom_out).pack(side="left", padx=5)

        ttk.Button(right, text="SAVE FINAL PDFs", command=self.save).pack(pady=(10,3))
        ttk.Button(right, text="Generate Index Only", command=self.generate_index).pack(pady=(0,8))

        # ---------- TABLE ----------
        table_container = tk.Frame(right)
        table_container.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(
            table_container,
            columns=("sno","dn","cust"),
            show="headings",
            height=20
        )
        self.tree.heading("sno", text="S.No")
        self.tree.heading("dn", text="Delivery Note No")
        self.tree.heading("cust", text="Customer Code")
        self.tree.column("sno", width=50, anchor="center")
        self.tree.column("dn", width=220)
        self.tree.column("cust", width=130)
        self.tree.pack(fill="both", expand=True)

        self.tree.tag_configure("done", background="#cce6ff")

        # ---------- STATUS ----------
        self.upload_lbl = tk.Label(right, text="Uploading: 0 / 0")
        self.upload_lbl.pack(side="bottom", pady=(0,3))

        self.progress = ttk.Progressbar(right, length=360)
        self.progress.pack(side="bottom", pady=(0,10))

        self.doc_var.trace_add("write", lambda *a: self.update_accuracy())
        self.cust_var.trace_add("write", lambda *a: self.update_accuracy())

        self.canvas.bind("<MouseWheel>", self.scroll)

    # ---------- CORE ----------
    def change_folder(self):
        global OUTPUT_FOLDER
        f = filedialog.askdirectory()
        if f:
            OUTPUT_FOLDER = f
            self.path_lbl.config(text=f"Save Location: {f}", fg="black")

    def load_pdf(self):
        global OUTPUT_FOLDER
        if not OUTPUT_FOLDER:
            messagebox.showwarning("Required", "Select save folder first")
            return
        p = filedialog.askopenfilename(filetypes=[("PDF","*.pdf")])
        if not p:
            return
        self.reader = PdfReader(p)
        self.pages = []
        self.index = 0
        self.progress["value"] = 0
        self.tree.delete(*self.tree.get_children())
        threading.Thread(target=self.process, args=(p,), daemon=True).start()

    def process(self, path):
        total = len(self.reader.pages)
        for i in range(1, total+1):
            img = convert_from_path(
                path, dpi=DPI, first_page=i, last_page=i,
                poppler_path=POPPLER_PATH
            )[0]

            text = ocr_page(img)
            self.pages.append({
                "page": i,
                "img": img,
                "doc": detect_doc(text),
                "cust": detect_customer(text),
                "ocr_doc": detect_doc(text),
                "ocr_cust": detect_customer(text),
                "done": False
            })

            self.progress["value"] = i/total*100
            self.upload_lbl.config(text=f"Uploading: {i} / {total}")
            self.root.update_idletasks()

        self.show_page()

    # ---------- NAV ----------
    def save_current(self):
        p = self.pages[self.index]
        p["doc"] = self.doc_var.get()
        p["cust"] = self.cust_var.get()
        p["done"] = True
        self.refresh_table()

    def show_page(self):
        p = self.pages[self.index]
        self.doc_var.set(p["doc"])
        self.cust_var.set(p["cust"])
        self.page_count_lbl.config(text=f"Page: {self.index+1} / {len(self.pages)}")
        self.update_accuracy()

        img = p["img"]
        w,h = img.size
        img = img.resize((int(w*self.zoom/100), int(h*self.zoom/100)))
        self.tkimg = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self.img_id, image=self.tkimg)
        self.canvas.coords(self.img_id,
                           self.canvas.winfo_width()/2,
                           self.canvas.winfo_height()/2)

    def next(self):
        if self.pages:
            self.save_current()
            if self.index < len(self.pages)-1:
                self.index += 1
                self.show_page()

    def prev(self):
        if self.index > 0:
            self.index -= 1
            self.show_page()

    def delete(self):
        if messagebox.askyesno("Confirm","Delete this page?"):
            self.pages.pop(self.index)
            self.index = max(0, self.index-1)
            self.refresh_table()
            self.show_page()

    def zoom_in(self):
        self.zoom = min(500, self.zoom+20)
        self.show_page()

    def zoom_out(self):
        self.zoom = max(10, self.zoom-20)
        self.show_page()

    def scroll(self, e):
        if e.state & 0x0004:
            self.zoom_in() if e.delta > 0 else self.zoom_out()
        else:
            self.canvas.yview_scroll(-1*(e.delta//120), "units")

    # ---------- TABLE ----------
    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        for i,p in enumerate(self.pages,1):
            tag=("done",) if p["done"] else ()
            self.tree.insert("", "end", values=(i,p["doc"],p["cust"]), tags=tag)

    def update_accuracy(self):
        p = self.pages[self.index]
        self.doc_acc.config(text=f"Accuracy: {accuracy(p['ocr_doc'], self.doc_var.get())}%")
        self.cust_acc.config(text=f"Accuracy: {accuracy(p['ocr_cust'], self.cust_var.get())}%")

    # ---------- SAVE (UNCHANGED) ----------
    def save(self):
        global OUTPUT_FOLDER
        self.save_current()
        grouped = {}
        for p in self.pages:
            k = (p["cust"] or "NO_CUSTOMER", p["doc"] or "UNMATCHED")
            grouped.setdefault(k, []).append(p["page"])

        rows=[]
        for (cust,doc), pages in grouped.items():
            folder = os.path.join(OUTPUT_FOLDER, cust)
            os.makedirs(folder, exist_ok=True)
            w = PdfWriter()
            for pg in pages:
                w.add_page(self.reader.pages[pg-1])
            fp = os.path.join(folder, f"{doc}.pdf")
            with open(fp,"wb") as f:
                w.write(f)
            rows.append([doc,cust,fp])

        with open(os.path.join(OUTPUT_FOLDER,"INDEX.csv"),"w",newline="",encoding="utf-8") as f:
            csv.writer(f).writerows(
                [["Document_No","Customer_Code","File_Location"], *rows]
            )

        messagebox.showinfo("Done","All PDFs saved & indexed")

    def generate_index(self):
        global OUTPUT_FOLDER
        rows=[]
        seen=set()
        for p in self.pages:
            k=(p["doc"] or "UNMATCHED", p["cust"] or "NO_CUSTOMER")
            if k in seen: continue
            seen.add(k)
            rows.append([k[0],k[1],os.path.join(OUTPUT_FOLDER,k[1],f"{k[0]}.pdf")])
        with open(os.path.join(OUTPUT_FOLDER,"INDEX.csv"),"w",newline="",encoding="utf-8") as f:
            csv.writer(f).writerows(
                [["Document_No","Customer_Code","File_Location"], *rows]
            )
        messagebox.showinfo("Index","INDEX.csv regenerated")

    def reset_app(self):
        self.pages=[]
        self.index=0
        self.reader=None
        self.doc_var.set("")
        self.cust_var.set("")
        self.page_count_lbl.config(text="Page: 0 / 0")
        self.progress["value"]=0
        self.upload_lbl.config(text="Uploading: 0 / 0")
        self.tree.delete(*self.tree.get_children())
        self.canvas.delete("all")
        self.img_id=self.canvas.create_image(0,0,anchor="center")

# ================= MAIN =================
DNReviewViewer()

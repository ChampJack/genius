import os
import shutil
import pandas as pd
import threading
from tkinter import *
from tkinter import filedialog, messagebox

def index_drive(start_dir, result_text):
    indexed_files = {}
    total_files = 0
    result_text.insert(END, f"🔍 Indexing started in: {start_dir}\n")
    result_text.update()

    for root, dirs, files in os.walk(start_dir):
        for file in files:
            total_files += 1
            filename_lower = file.lower()
            full_path = os.path.join(root, file)
            if filename_lower not in indexed_files:
                indexed_files[filename_lower] = full_path
        if total_files % 100 == 0:
            result_text.insert(END, f"Indexed {total_files} files...\n")
            result_text.update()

    result_text.insert(END, f"✅ Indexing complete. Total files indexed: {total_files}\n\n")
    result_text.update()
    return indexed_files

def process_file(filepath, status_label, result_text):
    try:
        df = pd.read_excel(filepath)
    except Exception as e:
        messagebox.showerror("Error", f"Failed to read Excel file: {e}")
        return

    required_cols = ['FileName', 'SearchPath', 'SaveToPath']
    if not all(col in df.columns for col in required_cols):
        messagebox.showerror("Error", f"Excel must have columns: {', '.join(required_cols)}")
        return

    found = 0
    not_found = 0
    failed = 0
    statuses = []
    indexed_cache = {}

    for index, row in df.iterrows():
        file_name = str(row['FileName']).strip()
        search_path = str(row['SearchPath']).strip()
        save_to_path = str(row['SaveToPath']).strip()

        if not file_name or not os.path.isdir(search_path):
            statuses.append("Invalid Input or Path")
            not_found += 1
            result_text.insert(END, f"⚠️ Skipping invalid row {index+2}\n")
            continue

        # Only index once per unique search path
        if search_path not in indexed_cache:
            indexed_cache[search_path] = index_drive(search_path, result_text)

        index_map = indexed_cache[search_path]
        result_text.insert(END, f"🔎 Searching for: {file_name}...\n")
        result_text.update()

        found_path = index_map.get(file_name.lower())

        if found_path:
            try:
                os.makedirs(save_to_path, exist_ok=True)
                shutil.copy2(found_path, os.path.join(save_to_path, os.path.basename(found_path)))
                statuses.append("Found and Copied")
                found += 1
                result_text.insert(END, f"✅ Found and copied: {file_name}\n")
            except Exception as e:
                statuses.append("Copy Failed")
                failed += 1
                result_text.insert(END, f"❌ Copy failed for: {file_name}\n")
        else:
            statuses.append("Not Found")
            not_found += 1
            result_text.insert(END, f"❌ Not found: {file_name}\n")

        result_text.update()
        status_label.config(text=f"Found: {found} | Not Found: {not_found} | Failed: {failed}")
        status_label.update()

    df['Status'] = statuses
    output_path = "SearchResults.xlsx"
    df.to_excel(output_path, index=False)
    result_text.insert(END, f"\n📁 Done. Results saved to {output_path}\n")
    messagebox.showinfo("Done", f"Process completed!\nFound: {found}, Not Found: {not_found}, Failed: {failed}")

def browse_file(entry_field):
    filename = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx")])
    if filename:
        entry_field.delete(0, END)
        entry_field.insert(0, filename)

def start_processing(entry_field, status_label, result_text):
    filepath = entry_field.get()
    if not os.path.isfile(filepath):
        messagebox.showerror("Error", "Please select a valid Excel file.")
        return
    result_text.delete(1.0, END)
    threading.Thread(target=process_file, args=(filepath, status_label, result_text), daemon=True).start()

def create_gui():
    root = Tk()
    root.title("File Search and Copy Tool")
    root.geometry("600x500")

    Label(root, text="Select Excel File:").pack(pady=5)
    entry_field = Entry(root, width=60)
    entry_field.pack(padx=10)
    Button(root, text="Browse", command=lambda: browse_file(entry_field)).pack(pady=5)

    Button(root, text="Start Processing", bg="green", fg="white", command=lambda: start_processing(entry_field, status_label, result_text)).pack(pady=10)

    status_label = Label(root, text="Status: Waiting", fg="blue")
    status_label.pack(pady=10)

    result_text = Text(root, height=18, width=70)
    result_text.pack(pady=5)

    root.mainloop()

if __name__ == "__main__":
    create_gui()

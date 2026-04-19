import os
import pandas as pd
from tqdm import tqdm
from datetime import datetime

base_path = r"V:\Agthia\Easyindex Output\2026\Mar 2026"

data = []

pbar = tqdm(desc="Processing PDFs")

for root, dirs, files in os.walk(base_path):
    for file in files:
        if file.lower().endswith(".pdf"):
            full_path = os.path.join(root, file)
            customer_code = os.path.basename(os.path.dirname(full_path))
            dn_part = file.replace("DN_", "").replace(".pdf", "").strip()

            data.append({
                "Customer Code": customer_code,
                "Delivery Note": dn_part,
                "Full Path": full_path
            })

            pbar.update(1)

pbar.close()

df = pd.DataFrame(data)

# ✅ Generate timestamp
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

# ✅ Create dynamic filename
output_filename = f"indexed_dns_{timestamp}.csv"

# ✅ Save file
df.to_csv(output_filename, index=False)

print(f"Done. File saved as {output_filename}")

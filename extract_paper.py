import fitz
doc = fitz.open("C:/Users/41228/AppData/Local/Temp/harnessx.pdf")
full_text = ""
for i, page in enumerate(doc):
    text = page.get_text()
    full_text += "\n=== PAGE " + str(i+1) + " ===\n" + text

with open("C:/Users/41228/AppData/Local/Temp/harnessx_text.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

print("Total pages:", len(doc))
print("Total chars:", len(full_text))
print("First 500 chars:", full_text[:500])

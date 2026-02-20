"""
Regenerate input.xlsx with ALL chapters set to 'no_notes_needed'
so the pipeline generates all 11 chapters and compiles the final book.
"""
import openpyxl
from openpyxl.styles import Font, PatternFill

HEADERS = (
    ["title", "notes_on_outline_before", "notes_on_outline_after", "status_outline_notes",
     "final_review_notes", "final_review_notes_status"]
    + [col for i in range(1, 12) for col in [f"chapter_notes_{i}", f"chapter_notes_status_{i}"]]
)

ROW = (
    [
        "The Rise of Artificial Intelligence",
        "Cover history, key milestones, and future trends of AI. Include real-world applications, ethics, and societal impact. Write for a general audience with no technical background.",
        "",
        "no_notes_needed",
        "",
        "no_notes_needed",
    ]
    + ["", "no_notes_needed"] * 11  # all 11 chapters approved
)

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Books"
ws.append(HEADERS)
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1A1A2E")
ws.append(ROW)
for col in ws.columns:
    ws.column_dimensions[col[0].column_letter].width = min(
        max(len(str(cell.value or "")) for cell in col) + 4, 50
    )
wb.save("input.xlsx")
print("✅ input.xlsx regenerated with all chapters approved.")

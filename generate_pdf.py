import os
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

def create_pdf():
    pdf_path = r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\ui_ux_audit_report.pdf"
    doc = SimpleDocTemplate(pdf_path, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    # Title
    story.append(Paragraph('UI/UX Audit Report', styles['Title']))
    story.append(Spacer(1, 0.2*inch))
    
    # Introduction
    intro_text = "I have executed a complete walk-through of the running frontend application using a headless browser. Below is an honest critique of the current UI/UX state, accompanied by real screenshots captured during this session."
    story.append(Paragraph(intro_text, styles['Normal']))
    story.append(Spacer(1, 0.2*inch))
    
    sections = [
        {
            "title": "1. Initial State: Case Selection & Video Upload",
            "images": [
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\initial_state_1783785762307.png",
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\case_and_video_selected_1783786127173.png"
            ],
            "critique": [
                "<b>Clutter & Hierarchy:</b> The visual hierarchy is extremely flat. The inputs for creating a new case vs. selecting an existing one feel glued together. For a non-technical user like a police officer, it might be confusing whether they are modifying a case or uploading a video.",
                "<b>Missing Feedback:</b> There is no clear drag-and-drop zone or visual indication of a successful file selection other than the standard browser input text changing."
            ]
        },
        {
            "title": "2. Reference Photo Upload",
            "images": [
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\ref_upload_screen_1783786145853.png",
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\ref_photo_uploaded_1783786155853.png"
            ],
            "critique": [
                "<b>Inconsistency:</b> The transition from video upload to reference upload feels abrupt. The user is suddenly on a new screen with a similar generic file input.",
                "<b>Visual Presentation:</b> The thumbnail for the uploaded reference photo is tiny and poorly framed. There is no clear way to verify the quality of the uploaded photo."
            ]
        },
        {
            "title": "3. Search Progress",
            "images": [
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\search_initializing_1783786169455.png",
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\search_progress_15_1783786272627.png",
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\search_progress_85_1783786286759.png"
            ],
            "critique": [
                "<b>Clarity:</b> The progress bar functions, but it lacks context. A user might wonder 'Progress of what? Extracting frames? Searching?'",
                "<b>Unfinished Feel:</b> The UI relies heavily on raw text rather than icons or skeletons. It feels very much like an internal developer tool rather than a polished product."
            ]
        },
        {
            "title": "4. Results & Verification",
            "images": [
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\search_results_completed_1783786305192.png",
                r"C:\Users\priya\.gemini\antigravity-ide\brain\baa0aa6d-89c6-4721-91ef-05c4e67614b5\match_confirmed_1783786323138.png"
            ],
            "critique": [
                "<b>Feedback Loop:</b> The confirm/reject workflow is functional, and the badge turns green/red, which is good. However, there's no explanation of what rejecting a match does (e.g., that it adjusts the threshold).",
                "<b>Missing Elements:</b> I could not trigger the multi-camera timeline view from the standard search flow, which indicates it might be buried or conditionally rendered in a way that isn't obvious. The PDF download button is present but lacks visual prominence."
            ]
        }
    ]

    for section in sections:
        story.append(Paragraph(section['title'], styles['Heading2']))
        story.append(Spacer(1, 0.1*inch))
        
        # Add images
        for img_path in section['images']:
            if os.path.exists(img_path):
                img = Image(img_path, width=400, height=400 * (9/16))
                story.append(img)
                story.append(Spacer(1, 0.1*inch))
            else:
                story.append(Paragraph(f"[Image Missing: {img_path}]", styles['Normal']))
                
        # Add critiques
        story.append(Paragraph("<b>Critique:</b>", styles['Normal']))
        for point in section['critique']:
            story.append(Paragraph("- " + point, styles['Normal']))
        story.append(Spacer(1, 0.3*inch))
        
    story.append(Paragraph("Overall Demo-Readiness Rating: 5/10", styles['Heading2']))
    story.append(Paragraph("<b>Justification:</b> The app is technically sound and functionally demonstrates the core value proposition (upload video -> upload face -> find matches -> verify). However, the presentation is extremely barebones. It relies heavily on default browser inputs and unstyled layouts. To a non-technical stakeholder, it will look like a 'backend testing harness' rather than a deployable law enforcement tool. The core features work, but the visual trust is missing.", styles['Normal']))
    story.append(Spacer(1, 0.2*inch))
    
    story.append(Paragraph("Single Highest-Impact UX Improvement", styles['Heading2']))
    story.append(Paragraph("<b>Standardize and Polish the Card/Layout System.</b> Instead of doing a massive rewrite, we should wrap the core sections (Upload, Reference, Results) in clean, modern CSS cards with distinct borders, drop shadows, and clear typography (e.g., using an Inter font and a cohesive color palette). Replacing the generic file inputs with a styled 'Drag and Drop' zone would instantly elevate the app from 'developer script' to 'premium software' without touching the underlying React logic.", styles['Normal']))
    
    doc.build(story)
    print("PDF generated successfully at:", pdf_path)

if __name__ == '__main__':
    create_pdf()

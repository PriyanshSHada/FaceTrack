import hmac
import hashlib
from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import reportlab

# Disable page compression so we can replace strings in the raw bytes
reportlab.rl_config.pageCompression = 0

doc = SimpleDocTemplate("test_hmac.pdf", title="Test HMAC_PLACEHOLDER_" + "0"*64)
styles = getSampleStyleSheet()
story = []
story.append(Paragraph("Hello World", styles['Normal']))
story.append(Paragraph("HMAC_PLACEHOLDER_" + "0"*64, styles['Normal']))
doc.build(story)

with open("test_hmac.pdf", "rb") as f:
    pdf_bytes = f.read()

placeholder = b"HMAC_PLACEHOLDER_" + b"0"*64

if placeholder in pdf_bytes:
    print(f"Found placeholder {pdf_bytes.count(placeholder)} times!")
    
    # Compute HMAC over the PDF with placeholder
    secret = b"my_super_secret"
    sig = hmac.new(secret, pdf_bytes, hashlib.sha256).hexdigest().encode('ascii')
    
    # Replace placeholder with signature
    final_bytes = pdf_bytes.replace(placeholder, b"HMAC_SIGNATURE_" + sig)
    
    with open("test_hmac_signed.pdf", "wb") as f:
        f.write(final_bytes)
        
    print(f"Signature applied: {sig.decode()}")
else:
    print("Placeholder not found in raw bytes!")

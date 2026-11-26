from sentence_transformers import SentenceTransformer
from PIL import Image
import io

clip_model = SentenceTransformer("clip-ViT-B-32")  # texto + imagen

def embed_text(text: str) -> list:
    return clip_model.encode(text).tolist()

def embed_image_bytes(image_bytes: bytes) -> list:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    return clip_model.encode(img).tolist()

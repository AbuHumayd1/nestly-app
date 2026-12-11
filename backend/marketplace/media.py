from io import BytesIO
from uuid import uuid4
from PIL import Image, ImageOps
from django.core.files.base import ContentFile
from rest_framework.exceptions import ValidationError

def sanitize_image(upload):
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError("Maximum image size is 5 MB.")
    try:
        with Image.open(upload) as image:
            if image.format not in {"JPEG","PNG","WEBP"} or image.width * image.height > 16000000:
                raise ValueError()
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((1200,1200))
            buffer = BytesIO()
            image.save(buffer,format="JPEG",quality=85)
    except (OSError,ValueError,Image.DecompressionBombError):
        raise ValidationError("Upload a valid JPEG, PNG or WebP image.")
    return ContentFile(buffer.getvalue(),name=f"{uuid4().hex}.jpg")

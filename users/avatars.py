from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

AVATAR_MAX_UPLOAD_SIZE = 5 * 1024 * 1024
AVATAR_SIZE = 512


def avatar_upload_to(instance, filename):
    return f'avatars/{uuid4().hex}.webp'


def process_avatar(uploaded_file) -> ContentFile:
    with Image.open(uploaded_file) as image:
        image = ImageOps.exif_transpose(image)
        image = ImageOps.fit(image.convert('RGB'), (AVATAR_SIZE, AVATAR_SIZE))
        buffer = BytesIO()
        image.save(buffer, format='WEBP', quality=85)
    return ContentFile(buffer.getvalue(), name='avatar.webp')

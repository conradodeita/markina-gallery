"""Geradores de arquivos de foto sintéticos, sem dados de câmera reais."""

from io import BytesIO
from struct import pack_into, unpack_from

from PIL import Image


def camera_mpo(size=(1200, 800), *, secondary_type=0x010002):
    """Cria uma foto primária com o tipo MPF de miniatura Full HD da câmera."""
    primary = Image.new("RGB", size, (12, 34, 56))
    secondary = Image.new("RGB", (96, 54), (224, 32, 16))
    output = BytesIO()
    primary.save(output, "MPO", save_all=True, append_images=[secondary])

    payload = bytearray(output.getvalue())
    # O codificador MPO do Pillow escreve um índice TIFF little-endian.
    mpf_start = payload.index(b"MPF\0") + 4
    ifd = mpf_start + unpack_from("<I", payload, mpf_start + 4)[0]
    entry_count = unpack_from("<H", payload, ifd)[0]
    entries = (unpack_from("<HHII", payload, ifd + 2 + 12 * index) for index in range(entry_count))
    offsets = next(offset for tag, _, _, offset in entries if tag == 0xB002)
    pack_into("<I", payload, mpf_start + offsets + 16, secondary_type)
    return bytes(payload)

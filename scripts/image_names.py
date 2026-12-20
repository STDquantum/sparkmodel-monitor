"""Image names use catalogue numbers, independent of upstream record IDs."""
import re


def image_prefix(brand, number):
    def component(value):
        # Escape separators and Windows-reserved characters without conflating SKUs.
        return re.sub(r'[^a-zA-Z0-9_-]', lambda m: '~' + m[0].encode().hex() + '~', value.strip())

    brand = component(brand.lower())
    number = component(number)
    if not brand or not number:
        raise ValueError('图片命名需要品牌和货号')
    if brand == 'bbr':
        number = number.lower()
    return f'{brand}-{number}'

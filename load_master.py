import django, os, re
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'zo_products.settings')
django.setup()

from v1.models.material_models import Category, SubCategory, Brand, Materials

# Reset catalog (keep users/countries)
Materials.objects.all().delete()
SubCategory.objects.all().delete()
Category.objects.all().delete()
Brand.objects.all().delete()

path = r'D:/zoeing/.cloud-attachments/82324cfd6a6cf483787e47bd3138924da6db225cbb7f596a303ce1984519fa80.txt'
lines = open(path, encoding='utf-8').read().splitlines()

rows = []
for line in lines:
    line = line.strip()
    if not line.startswith('|'):
        continue
    if '---' in line:
        continue
    cells = [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line)]
    # remove leading/trailing empty from outer pipes
    if cells and cells[0] == '':
        cells = cells[1:]
    if cells and cells[-1] == '':
        cells = cells[:-1]
    if len(cells) < 8:
        continue
    # header skip
    if cells[0].lower() == 'category':
        continue
    rows.append(cells)

cat_cache = {}
sub_cache = {}
brand_cache = {}

def get_cat(name):
    name = (name or '').strip()
    if not name:
        return None
    if name not in cat_cache:
        cat_cache[name] = Category.objects.create(name=name)
    return cat_cache[name]

def get_sub(cat, name):
    name = (name or '').strip()
    if not name or cat is None:
        return None
    key = (cat.id, name)
    if key not in sub_cache:
        sub_cache[key] = SubCategory.objects.create(name=name, category=cat)
    return sub_cache[key]

def get_brand(name):
    name = (name or '').strip()
    if not name:
        return None
    if name not in brand_cache:
        brand_cache[name] = Brand.objects.create(name=name)
    return brand_cache[name]

count_ok = 0
for idx, cells in enumerate(rows, start=1):
    category_name = cells[0]
    # sub_categoty (pipe list) ignored as grouping label
    product_category = cells[2]
    material_name = cells[3]
    description = cells[4]
    count_raw = cells[5]
    price_raw = cells[6]
    brand_name = cells[7]

    cat = get_cat(category_name)
    sub = get_sub(cat, product_category)
    brand = get_brand(brand_name)

    count_val = int(count_raw) if count_raw.isdigit() else None
    try:
        price_val = float(price_raw) if price_raw not in ('', None) else None
    except ValueError:
        price_val = None

    Materials.objects.create(
        name=material_name,
        description=description,
        count=count_val,
        opening_stock=0,
        price=price_val,
        zo_material_code=f'ZO-{idx:04d}',
        product_code=material_name,
        industry=category_name,
        category=cat,
        brand=brand,
        sub_category=sub,
    )
    count_ok += 1

print('Loaded materials:', count_ok)
print('Categories:', Category.objects.count())
print('SubCategories:', SubCategory.objects.count())
print('Brands:', Brand.objects.count())
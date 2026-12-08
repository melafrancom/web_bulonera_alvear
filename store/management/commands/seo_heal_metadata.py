"""
Management Command: seo_heal_metadata

Sanea de forma segura los campos SEO (meta_title, meta_description, meta_keywords,
image_alt) de productos cuyo nombre ya fue curado pero conservaron valores
placeholder con patrón 'Producto <código>' o están vacíos.

Uso:
    # Simular sin guardar cambios
    docker-compose exec bulonera_web python manage.py seo_heal_metadata --dry-run

    # Procesar una categoría específica
    docker-compose exec bulonera_web python manage.py seo_heal_metadata --category buloneria

    # Ejecutar saneamiento completo
    docker-compose exec bulonera_web python manage.py seo_heal_metadata
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from category.models import Category
from store.models import Product


class Command(BaseCommand):
    help = 'Sanea metadatos SEO congelados con placeholders en productos con nombre real.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Simula la ejecución sin guardar cambios en base de datos.',
        )
        parser.add_argument(
            '--category',
            type=str,
            help='Procesa solo una categoría (por slug). Ejemplo: buloneria',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=200,
            help='Productos por lote (control de RAM). Default: 200',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        category_slug = options['category']
        batch_size = options['batch_size']

        if batch_size <= 0:
            raise CommandError('--batch-size debe ser mayor a 0')

        self.stdout.write(self.style.WARNING('\n' + '=' * 70))
        self.stdout.write(self.style.SUCCESS('🔍 Escaneando productos para saneamiento SEO...'))
        self.stdout.write(self.style.WARNING('=' * 70 + '\n'))

        filters = Q(name__isnull=False) & ~Q(name__istartswith='Producto ')
        if category_slug:
            try:
                category = Category.objects.get(slug=category_slug)
                filters &= Q(category=category)
                self.stdout.write(f'📂 Categoría: {category.category_name}')
            except Category.DoesNotExist:
                raise CommandError(f'Categoría "{category_slug}" no encontrada')

        # CUIDADO: Cargar IDs en memoria evita subconsultas con LIMIT incompatibles con MariaDB.
        all_ids = list(
            Product.objects.filter(filters).order_by('id').values_list('id', flat=True)
        )
        total_candidates = len(all_ids)
        if total_candidates == 0:
            self.stdout.write(self.style.WARNING('⏭  No hay productos candidatos para procesar'))
            return

        self.stdout.write(self.style.SUCCESS(f'   Candidatos escaneados: {total_candidates:,}\n'))

        stats = {'updated': 0, 'skipped': 0, 'errors': 0}
        total_lotes = (total_candidates + batch_size - 1) // batch_size

        for lote_num in range(1, total_lotes + 1):
            inicio = (lote_num - 1) * batch_size
            fin = inicio + batch_size
            lote_ids = all_ids[inicio:fin]

            for product in Product.objects.filter(id__in=lote_ids).order_by('id'):
                if not product.has_real_name:
                    stats['skipped'] += 1
                    continue

                try:
                    changed_fields = self._detect_healable_fields(product)
                    if not changed_fields:
                        stats['skipped'] += 1
                        continue

                    if dry_run:
                        if stats['updated'] < 20:
                            self.stdout.write(
                                self.style.SUCCESS(
                                    f"   [DRY-RUN] {product.code}: {', '.join(changed_fields)}"
                                )
                            )
                        stats['updated'] += 1
                    else:
                        # PERF: Evitar encolar tareas de imagen cuando solo se sanean metadatos SEO.
                        product._skip_image_task = True
                        product.save(update_fields=changed_fields + ['modified_date'])
                        stats['updated'] += 1
                except Exception as exc:
                    stats['errors'] += 1
                    self.stdout.write(
                        self.style.ERROR(f'   ❌ {product.code} - Error: {exc}')
                    )

        self.stdout.write('\n' + self.style.WARNING('=' * 70))
        self.stdout.write(self.style.SUCCESS('📊 RESULTADO SANEAMIENTO SEO'))
        self.stdout.write(self.style.WARNING('=' * 70))
        self.stdout.write(self.style.SUCCESS(f'✅ Actualizados:       {stats["updated"]:,}'))
        self.stdout.write(f'⏭  Omitidos:           {stats["skipped"]:,}')
        self.stdout.write(self.style.ERROR(f'❌ Errores:            {stats["errors"]:,}'))
        self.stdout.write(self.style.WARNING('=' * 70 + '\n'))

        if dry_run:
            self.stdout.write(self.style.WARNING('⚠️  DRY RUN - No se guardaron cambios\n'))
        else:
            self.stdout.write(self.style.SUCCESS('✅ Metadatos saneados exitosamente\n'))

    @staticmethod
    def _detect_healable_fields(product: Product) -> list:
        """
        Evalúa campo por campo qué metadatos contienen placeholders automáticos o
        están vacíos y necesitan regeneración, respetando valores manuales curados.
        """
        changed = []
        if product._is_placeholder_seo_value(product.meta_title):
            changed.append('meta_title')
        if product._is_placeholder_seo_value(product.meta_description):
            changed.append('meta_description')
        if product._is_placeholder_seo_value(product.meta_keywords):
            changed.append('meta_keywords')
        if product._is_placeholder_seo_value(product.image_alt):
            changed.append('image_alt')
        return changed

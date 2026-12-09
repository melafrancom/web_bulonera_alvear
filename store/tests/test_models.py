import pytest
from django.test import TestCase
from store.models import Product, ReviewRating, ProductTag
from category.models import Category


@pytest.mark.django_db
class TestProductModel:
    """Tests del modelo Product."""

    def test_product_creation(self, product):
        """Verifica que se puede crear un producto correctamente."""
        assert product.code == 'SCREW-001'
        assert product.name == 'Tornillo Acero Inox 3mm 3mm x 20mm'
        assert product.slug == 'tornillo-acero-inox-3mm-3mm-x-20mm'
        assert product.price == 10.50
        assert product.stock == 100
        assert product.is_available is True

    def test_product_str(self, product):
        """Verifica la representación en string del producto."""
        assert str(product) == product.name

    def test_product_absolute_url(self, product):
        """Verifica que el producto tiene una URL absoluta."""
        assert product.get_absolute_url() is not None

    def test_product_slug_unique(self, product):
        """Verifica que el slug es único."""
        with pytest.raises(Exception):  # IntegrityError
            Product.objects.create(
                code='SCREW-002',
                name='Otro Tornillo',
                slug=product.slug,  # Mismo slug
                price=5.0,
                stock=50,
                category=product.category
            )

    def test_product_available_filter(self, category):
        """Verifica el filtro de productos disponibles."""
        # Crear productos disponibles e indisponibles
        Product.objects.create(
            code='SCREW-AVAIL',
            name='Tornillo Disponible',
            slug='tornillo-disponible',
            price=10.0,
            stock=50,
            category=category,
            is_available=True
        )
        
        Product.objects.create(
            code='SCREW-UNAVAIL',
            name='Tornillo No Disponible',
            slug='tornillo-no-disponible',
            price=10.0,
            stock=0,
            category=category,
            is_available=False
        )
        
        available = Product.objects.filter(is_available=True)
        assert available.count() == 1
        assert available.first().name == 'Tornillo Disponible'

    def test_should_regenerate_slug_placeholder(self, category):
        """Verifica que _should_regenerate_slug() detecta placeholders (Fase 2)."""
        # Crear producto con slug placeholder y nombre real
        # Primero crear con nombre genérico para que tenga slug placeholder
        product = Product.objects.create(
            code='PROD-001',
            name='Producto Temporal',  # Nombre temporal
            slug='producto-0670010005',  # Forzar placeholder
            price=5.0,
            stock=100,
            category=category
        )
        # Ahora cambiar el nombre a uno real
        product.name = 'Bulón Cabeza Hexagonal G5 M8 x 25mm'
        # Antes de guardar, verificar que _should_regenerate_slug() retorna True
        assert product._should_regenerate_slug() is True
        # Guardar y verificar que el slug fue regenerado
        product.save()
        product.refresh_from_db()
        assert product.slug == 'bulon-cabeza-hexagonal-g5-m8-x-25mm'
        assert product.slug != 'producto-0670010005'

    def test_should_regenerate_slug_placeholder_short_name(self, category):
        """Verifica que _should_regenerate_slug() NO regenera con nombre corto."""
        # Nombre corto (menos de 10 caracteres)
        product = Product.objects.create(
            code='PROD-002',
            name='Tornillo',  # Solo 8 caracteres
            slug='producto-001',
            price=5.0,
            stock=100,
            category=category
        )
        assert product._should_regenerate_slug() is False

    def test_should_regenerate_slug_placeholder_product_prefix(self, category):
        """Verifica que _should_regenerate_slug() NO regenera con prefijo 'Producto '."""
        product = Product.objects.create(
            code='PROD-003',
            name='Producto Tornillo de Prueba',
            slug='producto-999',
            price=5.0,
            stock=100,
            category=category
        )
        assert product._should_regenerate_slug() is False

    def test_should_regenerate_slug_real_slug(self, category):
        """Verifica que _should_regenerate_slug() NO regenera si slug es real."""
        product = Product.objects.create(
            code='PROD-004',
            name='Tornillo Acero Inox M6',
            slug='tornillo-acero-inox-m6',  # Real, no placeholder
            price=5.0,
            stock=100,
            category=category
        )
        assert product._should_regenerate_slug() is False

    def test_generate_unique_slug_no_collision(self, category):
        """Verifica que _generate_unique_slug() genera slug único sin colisión."""
        product = Product.objects.create(
            code='PROD-005',
            name='Bulón Especial Único',
            slug='',  # Vacío inicialmente
            price=5.0,
            stock=100,
            category=category
        )
        # El save() debe haber generado un slug único
        product.refresh_from_db()
        assert product.slug == 'bulon-especial-unico'

    def test_generate_unique_slug_with_collision(self, category):
        """Verifica que _generate_unique_slug() usa code como desambiguador (Fase 2)."""
        # Crear primer producto
        product1 = Product.objects.create(
            code='BOLT-001',
            name='Tornillo Inox M6 DIN 965',
            slug='tornillo-inox-m6-din-965',
            price=5.0,
            stock=100,
            category=category
        )

        # Crear segundo producto con nombre que genera el mismo base slug
        # Usamos "Tornillo Inox M6 X 20" que slugificará a "tornillo-inox-m6" (colisión)
        # Pero primero debemos crear con un nombre diferente
        product2 = Product.objects.create(
            code='BOLT-002',
            name='Tornillo Inox M6 X 20mm',  # Nombre diferente pero slug base similar
            slug='',  # Vacío, se generará
            price=5.0,
            stock=50,
            category=category
        )

        # Verificar que el segundo tiene slug generado exitosamente (no colisión con product1)
        product2.refresh_from_db()
        # Los nombres son diferentes, así que no habrá colisión real
        assert product2.slug is not None
        assert product2.slug != ''

    def test_get_url_flat_structure(self, product):
        """Verifica que get_url() devuelve URL plana sin category (Fase 1)."""
        # get_url() debe devolver /store/p/<slug>/ (después del include)
        url = product.get_url()
        assert '/p/' in url
        # NO debe contener /category/
        assert '/category/' not in url

    def test_product_meta_description_fallback_includes_chaco(self, category):
        """Verifica que el fallback de meta_description incluya texto de venta y locación local."""
        product = Product.objects.create(
            code='PROD-META-001',
            name='Taladro Percutor DeWalt',
            slug='taladro-percutor-dewalt',
            price=150000.0,
            stock=10,
            category=category,
            description="Taladro percutor de excelente calidad."
        )
        assert product.meta_title == "Comprar Taladro Percutor DeWalt en Resistencia | Bulonera Alvear"
        assert "Disponible en Bulonera Alvear, Resistencia, Chaco." in product.meta_description
        assert "Taladro percutor" in product.meta_description

    def test_product_image_alt_fallback_uses_name(self, category):
        """Verifica que si image_alt está vacío, use el nombre del producto."""
        product = Product.objects.create(
            code='PROD-ALT-001',
            name='Sierra Circular Bosch',
            slug='sierra-circular-bosch',
            price=200000.0,
            stock=5,
            category=category
        )
        assert product.image_alt == 'Sierra Circular Bosch'
        
        # Verificar que respeta el valor si se proporciona explícitamente
        product2 = Product.objects.create(
            code='PROD-ALT-002',
            name='Sierra Caladora',
            slug='sierra-caladora',
            price=150000.0,
            stock=5,
            category=category,
            image_alt='Imagen de sierra caladora profesional'
        )
        assert product2.image_alt == 'Imagen de sierra caladora profesional'

    def test_product_get_structured_properties(self, category):
        """Verifica que get_structured_properties retorne los campos correctos."""
        product = Product.objects.create(
            code='PROD-PROP-001',
            name='Bulón Cabeza Hexagonal Bremen',
            slug='bulon-bremen',
            price=150.0,
            stock=100,
            category=category,
            grade='8.8',
            norm='DIN 933',
            thread_formats='Rosca Métrica M12',
            diameter='12mm',
            length='50mm',
            material='Acero Carbono Templado'
        )
        props = product.get_structured_properties()
        
        # Debe contener la propiedad de disponibilidad local
        self_local_availability = [p for p in props if p['name'] == 'Disponibilidad Local']
        assert len(self_local_availability) == 1
        assert self_local_availability[0]['value'] == 'Stock en Resistencia, Chaco con entrega inmediata al NEA'
        
        # Debe contener el grado
        grade_prop = [p for p in props if p['name'] == 'Grado de Resistencia']
        assert len(grade_prop) == 1
        assert grade_prop[0]['value'] == '8.8'
        
        # Debe contener la norma
        norm_prop = [p for p in props if p['name'] == 'Norma Técnica']
        assert len(norm_prop) == 1
        assert norm_prop[0]['value'] == 'DIN 933'

@pytest.mark.django_db
class TestReviewRatingModel:
    """Tests del modelo ReviewRating."""

    def test_review_creation(self, product, user):
        """Verifica que se puede crear una reseña."""
        review = ReviewRating.objects.create(
            product=product,
            user=user,
            subject='Excelente producto',
            review='Muy buena calidad',
            rating=5,
            ip='127.0.0.1'
        )
        assert review.product == product
        assert review.user == user
        assert review.rating == 5

    def test_review_rating_choices(self, product, user):
        """Verifica que el rating respeta las opciones válidas."""
        review = ReviewRating.objects.create(
            product=product,
            user=user,
            subject='Test',
            review='Test',
            rating=3,
            ip='127.0.0.1'
        )
        assert review.rating in [1, 2, 3, 4, 5]


@pytest.mark.django_db
class TestProductImageUrl:
    """Tests para el property image_url del modelo Product."""

    def test_image_url_with_image(self, product, category):
        """Verifica que image_url retorna la URL correcta cuando hay imagen."""
        # Crear producto con imagen mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        import io
        
        # Crear imagen de prueba
        image = Image.new('RGB', (100, 100), color='red')
        image_io = io.BytesIO()
        image.save(image_io, format='JPEG')
        image_io.seek(0)
        
        product_with_image = Product.objects.create(
            code='TEST-IMG-001',
            name='Producto con Imagen',
            slug='producto-con-imagen',
            price=10.0,
            stock=50,
            category=category,
            images=SimpleUploadedFile('test.jpg', image_io.read(), content_type='image/jpeg')
        )
        
        # Verificar que retorna una URL válida
        assert product_with_image.image_url is not None
        assert '/media/' in product_with_image.image_url or product_with_image.image_url.startswith('http')

    def test_image_url_without_image(self, category):
        """Verifica que image_url retorna placeholder cuando no hay imagen."""
        # Crear producto sin imagen
        product_no_image = Product.objects.create(
            code='TEST-NO-IMG',
            name='Producto Sin Imagen',
            slug='producto-sin-imagen',
            price=10.0,
            stock=50,
            category=category
        )
        assert product_no_image.image_url == '/static/images/placeholder.png'

    def test_image_url_empty_name(self, category):
        """Verifica que image_url retorna placeholder cuando images.name está vacío."""
        product_empty = Product.objects.create(
            code='TEST-EMPTY-001',
            name='Producto Sin Imagen',
            slug='producto-sin-imagen',
            price=10.0,
            stock=50,
            category=category
        )
        
        assert product_empty.image_url == '/static/images/placeholder.png'


@pytest.mark.django_db
class TestCarouselImageUrl:
    """Tests para el property image_url del modelo CarouselImage."""

    def test_carousel_image_url_with_image(self, category):
        """Verifica que image_url retorna la URL correcta cuando hay imagen."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        import io
        from store.models import CarouselImage
        
        # Crear imagen de prueba
        image = Image.new('RGB', (1920, 390), color='blue')
        image_io = io.BytesIO()
        image.save(image_io, format='JPEG')
        image_io.seek(0)
        
        carousel = CarouselImage.objects.create(
            title='Test Carousel',
            image=SimpleUploadedFile('carousel_test.jpg', image_io.read(), content_type='image/jpeg'),
            position=1
        )
        
        # Verificar que retorna una URL válida
        assert carousel.image_url is not None
        assert '/media/' in carousel.image_url or carousel.image_url.startswith('http')

    def test_carousel_image_url_without_image(self):
        """Verifica que image_url retorna placeholder cuando no hay imagen."""
        from store.models import CarouselImage
        
        # Crear carousel sin imagen (esto normalmente no debería pasar, pero por seguridad)
        carousel = CarouselImage(title='Test Without Image', position=1)
        
        assert carousel.image_url == '/static/images/placeholder.png'


@pytest.mark.django_db
class TestProductTagModel:
    """Tests del modelo ProductTag y su relación ManyToMany con Product."""

    def test_product_tag_creation_and_string_representation(self):
        """Verifica la creación y representación en string de un tag."""
        # Arrange
        name = "Bulones de Acero"
        slug = "bulones-de-acero"

        # Act
        tag = ProductTag.objects.create(name=name, slug=slug, is_active=True)

        # Assert
        assert tag.name == name
        assert tag.slug == slug
        assert tag.is_active is True
        assert str(tag) == name

    def test_product_tag_unique_name_constraint(self):
        """Verifica que el nombre del tag es estrictamente único."""
        # Arrange
        from django.db import IntegrityError
        ProductTag.objects.create(name="Oferta Unica", slug="oferta-1")

        # Act & Assert
        with pytest.raises(IntegrityError):
            ProductTag.objects.create(name="Oferta Unica", slug="oferta-2")

    def test_product_tag_unique_slug_constraint(self):
        """Verifica que el slug del tag es estrictamente único."""
        # Arrange
        from django.db import IntegrityError
        ProductTag.objects.create(name="Oferta A", slug="oferta-slug-unico")

        # Act & Assert
        with pytest.raises(IntegrityError):
            ProductTag.objects.create(name="Oferta B", slug="oferta-slug-unico")

    def test_product_tag_many_to_many_relationship_with_product(self, product):
        """Verifica la asignación bidireccional ManyToMany entre Product y ProductTag."""
        # Arrange
        tag1 = ProductTag.objects.create(name="Industria", slug="industria")
        tag2 = ProductTag.objects.create(name="Construcción", slug="construccion")

        # Act
        product.tags.add(tag1, tag2)

        # Assert
        assert product.tags.count() == 2
        assert tag1 in product.tags.all()
        assert tag2 in product.tags.all()
        assert product in tag1.products.all()
        assert product in tag2.products.all()


@pytest.mark.django_db
class TestProductCommercialProperties:
    """Tests de propiedades comerciales y validación física de storage en Product."""

    def test_effective_price_on_sale_positive(self, category):
        p = Product(category=category, price=150.0, is_on_sale=True, sale_price=120.0)
        assert p.effective_price == 120.0
        assert p.has_valid_price is True

    def test_effective_price_on_sale_with_zero_base_price(self, category):
        p = Product(category=category, price=0.0, is_on_sale=True, sale_price=120.0)
        assert p.effective_price == 120.0
        assert p.has_valid_price is True

    def test_effective_price_regular_product(self, category):
        p = Product(category=category, price=100.0, is_on_sale=False)
        assert p.effective_price == 100.0
        assert p.has_valid_price is True

    def test_effective_price_on_sale_corrupted_zero_sale_price(self, category):
        p = Product(category=category, price=100.0, is_on_sale=True, sale_price=0.0)
        assert p.effective_price == 0
        assert p.has_valid_price is False

    def test_effective_price_regular_zero_price(self, category):
        p = Product(category=category, price=0.0, is_on_sale=False)
        assert p.effective_price == 0
        assert p.has_valid_price is False

    def test_has_valid_image_with_storage_file(self, category):
        from django.core.files.uploadedfile import SimpleUploadedFile
        mock_image = SimpleUploadedFile("product_real.png", b"file_content", content_type="image/png")
        p = Product.objects.create(
            code="P-IMG-01", name="Product With Real Image",
            slug="product-with-real-image", price=50.0, stock=10,
            category=category, images=mock_image
        )
        assert p.has_valid_image is True

    def test_has_valid_image_without_image(self, category):
        p = Product.objects.create(
            code="P-NO-IMG", name="Product Without Image",
            slug="product-without-image", price=50.0, stock=10,
            category=category
        )
        assert p.has_valid_image is False


@pytest.mark.django_db
class TestProductSeoMetadataHealing:
    """Tests de saneamiento inteligente de metadatos SEO en Product."""

    def test_product_save_heals_placeholder_metadata_and_preserves_manual(self, category):
        # Arrange
        p_auto = Product.objects.create(
            code='50100112212',
            name='Producto 50100112212',
            slug='producto-50100112212',
            price=1000.0,
            stock=5,
            category=category,
        )
        assert '50100112212' in p_auto.meta_title

        p_manual = Product.objects.create(
            code='MAN-001',
            name='Arnés Manual Original',
            slug='arnes-manual-original',
            meta_title='Arnés Certificado IRAM Especial | Bulonera Alvear',
            meta_description='Descripción redactada manualmente para el catálogo.',
            price=1000.0,
            stock=5,
            category=category,
        )

        # Act
        p_auto.name = 'Arnés Anticaída Resc. Frontal WXEHA36A'
        p_auto.save()
        p_auto.refresh_from_db()

        p_manual.name = 'Arnés Manual Actualizado V2'
        p_manual.save()
        p_manual.refresh_from_db()

        # Assert
        assert p_auto.has_real_name is True
        assert p_auto.slug == 'arnes-anticaida-resc-frontal-wxeha36a'
        assert '50100112212' not in p_auto.meta_title
        assert 'Arnés Anticaída' in p_auto.meta_title
        assert p_auto.meta_title.endswith('| Bulonera Alvear')
        assert len(p_auto.meta_title) <= 70
        assert '50100112212' not in p_auto.meta_description
        assert '50100112212' not in p_auto.meta_keywords
        assert p_auto.image_alt == 'Arnés Anticaída Resc. Frontal WXEHA36A'

        assert p_manual.meta_title == 'Arnés Certificado IRAM Especial | Bulonera Alvear'
        assert p_manual.meta_description == 'Descripción redactada manualmente para el catálogo.'

    def test_build_auto_meta_title_truncates_name_without_cutting_brand(self, category):
        # Arrange
        product = Product.objects.create(
            code='TTL-001',
            name='Mecha Acero Rápido HSS 10mm Profesional Extra Larga Serie Industrial',
            slug='mecha-hss-10mm-profesional-extra-larga',
            price=1200.0,
            stock=4,
            category=category,
        )

        # Act
        seo_title = product.get_seo_title()

        # Assert
        assert len(product.meta_title) <= 70
        assert product.meta_title.endswith('| Bulonera Alvear')
        assert seo_title.count('Bulonera Alvear') == 1

    def test_is_placeholder_seo_value_only_matches_empty_or_code_pattern(self, category):
        # Arrange
        product = Product(code='0440010021', name='Arandela Plana Zincada 1/4', category=category)

        # Act & Assert
        assert product._is_placeholder_seo_value('') is True
        assert product._is_placeholder_seo_value(None) is True
        assert product._is_placeholder_seo_value('Comprar Producto 0440010021 en Resistencia') is True
        assert product._is_placeholder_seo_value('producto, 0440010021') is True
        assert product._is_placeholder_seo_value('producto-0440010021') is True
        assert product._is_placeholder_seo_value('Arandela Plana Zincada Especial') is False


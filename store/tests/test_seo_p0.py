"""
Tests unitarios y de integración para el Plan P0 de Saneamiento SEO e Indexación (GSC).
"""
import io
import re
from io import StringIO

import openpyxl
import pytest
from django.core.management import call_command
from django.urls import reverse

from blog.models import Post, PostTag
from category.models import Category
from store.models import Product
from store.services import ProductService
from store.sitemaps import ProductSitemap


@pytest.mark.django_db
class TestSeoP0Redirects:
    """Verifica redirecciones 301 en 1 salto y preservación de 404 para SKUs inexistentes."""

    def test_store_p_placeholder_redirects_301_to_curated_slug(self, client, category):
        product = Product.objects.create(
            code='0440010021',
            name='Arandela Plana Zincada 1/4 x STD',
            slug='arandela-plana-zincada-14-x-std',
            price=150.0,
            stock=10,
            category=category,
        )
        response = client.get('/store/p/producto-0440010021/', follow=False)
        assert response.status_code == 301
        assert response['Location'] == product.get_url()

    def test_flat_p_routes_redirect_301_in_one_hop(self, client, category):
        product = Product.objects.create(
            code='50100112212',
            name='Arnés Anticaída Resc. Frontal WXEHA36A',
            slug='arnes-anticaida-resc-frontal-wxeha36a',
            price=25000.0,
            stock=5,
            category=category,
        )

        resp_curated = client.get(f'/p/{product.slug}/', follow=False)
        assert resp_curated.status_code == 301
        assert resp_curated['Location'] == product.get_url()

        resp_placeholder = client.get('/p/producto-50100112212/', follow=False)
        assert resp_placeholder.status_code == 301
        assert resp_placeholder['Location'] == product.get_url()

    def test_legacy_category_product_placeholder_redirects_301_in_one_hop(self, client, category):
        product = Product.objects.create(
            code='09600504032',
            name='Chaveta Partida Acero 5x40mm',
            slug='chaveta-partida-acero-5x40mm',
            price=80.0,
            stock=50,
            category=category,
        )
        response = client.get(
            f'/store/category/{category.slug}/product/producto-09600504032/',
            follow=False,
        )
        assert response.status_code == 301
        assert response['Location'] == product.get_url()

    def test_nonexistent_placeholder_codes_return_404_directly(self, client, category):
        for url in (
            '/store/p/producto-99999999/',
            '/p/producto-99999999/',
            '/p/slug-inexistente-p0/',
            f'/store/category/{category.slug}/product/producto-99999999/',
        ):
            response = client.get(url, follow=False)
            assert response.status_code == 404


@pytest.mark.django_db
class TestSeoP0CanonicalsAndRobots:
    """Verifica etiqueta canonical única bajo SITE_URL y directivas robots coherentes."""

    @pytest.fixture(autouse=True)
    def _configure_seo_settings(self, settings):
        settings.ALLOWED_HOSTS = ['*']
        settings.SITE_URL = 'https://buloneraalvear.online'

    @staticmethod
    def _extract_canonical(html_text: str) -> str:
        matches = re.findall(r'<link\s+rel="canonical"\s+href="([^"]+)"', html_text)
        assert len(matches) == 1, f"Se esperaba 1 canonical, se encontraron {len(matches)}: {matches}"
        return matches[0]

    def test_single_canonical_uses_site_url_even_when_requested_via_www(self, client, category, user):
        product = Product.objects.create(
            code='CAN-001',
            name='Bulón Hexagonal Canónico 10x50',
            slug='bulon-hexagonal-canonico-10x50',
            price=500.0,
            stock=15,
            category=category,
        )
        tag = PostTag.objects.create(name='Bulonería', slug='buloneria')
        post = Post.objects.create(
            title='Guía Técnica de Bulones',
            slug='guia-tecnica-bulones',
            content='<p>Contenido técnico</p>',
            author=user,
            is_published=True,
        )
        post.tags.add(tag)

        urls_expected = [
            ('/', 'https://buloneraalvear.online/'),
            ('/store/', 'https://buloneraalvear.online/store/'),
            (product.get_url(), f'https://buloneraalvear.online{product.get_url()}'),
            ('/blog/', 'https://buloneraalvear.online/blog/'),
            (post.get_absolute_url(), f'https://buloneraalvear.online{post.get_absolute_url()}'),
            (reverse('contact:contact'), 'https://buloneraalvear.online/contact/'),
        ]

        for path, expected_canonical in urls_expected:
            response = client.get(path, HTTP_HOST='www.buloneraalvear.online')
            assert response.status_code == 200
            html_text = response.content.decode('utf-8')
            assert self._extract_canonical(html_text) == expected_canonical

    def test_pagination_is_indexable_with_self_canonical_and_filters_are_noindex(self, client, category):
        for i in range(31):
            Product.objects.create(
                code=f'PAG-{i:03d}',
                name=f'Producto Paginación Técnica Número {i:03d}',
                slug=f'producto-paginacion-tecnica-{i:03d}',
                price=100.0 + i,
                stock=5,
                category=category,
                is_available=True,
            )

        resp_p2 = client.get('/store/?page=2')
        assert resp_p2.status_code == 200
        html_p2 = resp_p2.content.decode('utf-8')
        assert self._extract_canonical(html_p2) == 'https://buloneraalvear.online/store/?page=2'
        assert 'name="robots" content="noindex' not in html_p2

        resp_filtered = client.get('/store/?brand=ACME&sort_by=id')
        assert resp_filtered.status_code == 200
        html_filtered = resp_filtered.content.decode('utf-8')
        assert self._extract_canonical(html_filtered) == 'https://buloneraalvear.online/store/'
        assert '<meta name="robots" content="noindex, follow">' in html_filtered

        resp_offers_filtered = client.get('/store/offers/?brand=KRONOS')
        assert resp_offers_filtered.status_code == 200
        html_offers = resp_offers_filtered.content.decode('utf-8')
        assert self._extract_canonical(html_offers) == 'https://buloneraalvear.online/store/offers/'
        assert '<meta name="robots" content="noindex, follow">' in html_offers

        resp_search = client.get('/store/search/?q=bulon')
        assert resp_search.status_code == 200
        html_search = resp_search.content.decode('utf-8')
        assert self._extract_canonical(html_search) == 'https://buloneraalvear.online/store/search/'
        assert '<meta name="robots" content="noindex, follow">' in html_search

    def test_blog_tag_filter_emits_noindex_and_single_canonical(self, client, user):
        tag = PostTag.objects.create(name='Tornillos', slug='tornillos')
        post = Post.objects.create(
            title='Uso de Tornillos',
            slug='uso-de-tornillos',
            content='<p>Texto</p>',
            author=user,
            is_published=True,
        )
        post.tags.add(tag)

        resp = client.get('/pt/blog/?tag=tornillos', HTTP_HOST='www.buloneraalvear.online')
        assert resp.status_code == 200
        html_text = resp.content.decode('utf-8')
        assert self._extract_canonical(html_text) == 'https://buloneraalvear.online/pt/blog/'
        assert '<meta name="robots" content="noindex, follow">' in html_text


@pytest.mark.django_db
class TestSeoP0MetadataHealingAndSitemap:
    """Verifica regeneración inteligente de metadatos SEO, título sin duplicación y sitemap."""

    def test_product_save_heals_placeholder_metadata_and_preserves_manual(self, category):
        p_auto = Product.objects.create(
            code='50100112212',
            name='Producto 50100112212',
            slug='producto-50100112212',
            price=1000.0,
            stock=5,
            category=category,
        )
        assert '50100112212' in p_auto.meta_title

        p_auto.name = 'Arnés Anticaída Resc. Frontal WXEHA36A'
        p_auto.save()
        p_auto.refresh_from_db()

        assert p_auto.slug == 'arnes-anticaida-resc-frontal-wxeha36a'
        assert '50100112212' not in p_auto.meta_title
        assert 'Arnés Anticaída' in p_auto.meta_title
        assert p_auto.meta_title.endswith('| Bulonera Alvear')
        assert len(p_auto.meta_title) <= 70
        assert '50100112212' not in p_auto.meta_description
        assert '50100112212' not in p_auto.meta_keywords
        assert p_auto.image_alt == 'Arnés Anticaída Resc. Frontal WXEHA36A'

        # Metadato manual debe conservarse intacto al editar nombre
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
        p_manual.name = 'Arnés Manual Actualizado V2'
        p_manual.save()
        p_manual.refresh_from_db()
        assert p_manual.meta_title == 'Arnés Certificado IRAM Especial | Bulonera Alvear'
        assert p_manual.meta_description == 'Descripción redactada manualmente para el catálogo.'

    def test_product_detail_title_never_duplicates_brand_suffix(self, client, category):
        product = Product.objects.create(
            code='TTL-001',
            name='Mecha Acero Rápido HSS 10mm Profesional Extra Larga',
            slug='mecha-hss-10mm-profesional',
            price=1200.0,
            stock=4,
            category=category,
        )
        assert product.get_seo_title().count('Bulonera Alvear') == 1
        assert len(product.meta_title) <= 70
        assert product.meta_title.endswith('| Bulonera Alvear')

        response = client.get(product.get_url())
        assert response.status_code == 200
        html_text = response.content.decode('utf-8')
        title_match = re.search(r'<title>(.*?)</title>', html_text, re.DOTALL)
        assert title_match is not None
        assert title_match.group(1).count('Bulonera Alvear') == 1

    def test_import_from_file_heals_frozen_placeholder_meta_title(self, category):
        Product.objects.create(
            code='50100112212',
            name='Producto 50100112212',
            slug='producto-50100112212',
            price=1000.0,
            stock=3,
            category=category,
        )
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['code', 'name', 'price', 'category', 'meta_title'])
        ws.append([
            '50100112212',
            'Arnés Anticaída Resc. Frontal WXEHA36A',
            1500,
            category.category_name,
            'Comprar Producto 50100112212 en Resistencia | Bulonera Alvear',
        ])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        buf.name = 'import.xlsx'

        res = ProductService.import_from_file(buf)
        assert res.errors == 0
        updated = Product.objects.get(code='50100112212')
        assert updated.slug == 'arnes-anticaida-resc-frontal-wxeha36a'
        assert '50100112212' not in updated.meta_title
        assert 'Arnés Anticaída' in updated.meta_title

    def test_sitemap_excludes_placeholders_and_includes_zero_stock_curated(self, client, category):
        curated_in_stock = Product.objects.create(
            code='SM-001',
            name='Bulón Hexagonal Curado En Stock',
            slug='bulon-hexagonal-curado-en-stock',
            price=100.0,
            stock=10,
            category=category,
            is_available=True,
        )
        curated_zero_stock = Product.objects.create(
            code='SM-002',
            name='Bulón Hexagonal Curado Sin Stock',
            slug='bulon-hexagonal-curado-sin-stock',
            price=100.0,
            stock=0,
            category=category,
            is_available=True,
        )
        placeholder = Product.objects.create(
            code='SM-003',
            name='Producto SM-003',
            slug='producto-sm-003',
            price=100.0,
            stock=10,
            category=category,
            is_available=True,
        )
        placeholder_slug_only = Product.objects.create(
            code='SM-004',
            name='Tuerca Hexagonal Real',
            slug='producto-sm-004',
            price=100.0,
            stock=10,
            category=category,
            is_available=True,
        )
        # Forzar slug placeholder en BD para aislar el filtro de sitemap
        Product.objects.filter(pk=placeholder_slug_only.pk).update(slug='producto-sm-004')

        items = list(ProductSitemap().items())
        assert [p.id for p in items] == sorted([curated_in_stock.id, curated_zero_stock.id])
        assert placeholder not in items
        assert placeholder_slug_only not in items

        resp = client.get('/sitemap.xml')
        assert resp.status_code == 200
        xml = resp.content.decode('utf-8')
        assert curated_in_stock.get_url() in xml
        assert placeholder.get_url() not in xml

    def test_seo_heal_metadata_command_dry_run_and_apply(self, category):
        other_cat = Category.objects.create(category_name='Seguridad', slug='seguridad')
        p_frozen = Product.objects.create(
            code='HEAL-001',
            name='Producto HEAL-001',
            slug='producto-heal-001',
            price=500.0,
            stock=5,
            category=category,
        )
        Product.objects.filter(pk=p_frozen.pk).update(
            name='Cinta Métrica Acero 5m Curada',
            slug='cinta-metrica-acero-5m-curada',
        )

        p_manual = Product.objects.create(
            code='HEAL-002',
            name='Casco Seguridad Industrial',
            slug='casco-seguridad-industrial',
            meta_title='Casco Certificado Manual | Bulonera Alvear',
            meta_description='Descripción manual certificada.',
            price=800.0,
            stock=5,
            category=other_cat,
        )

        # 1. Dry-run no escribe
        out_dry = StringIO()
        call_command('seo_heal_metadata', '--dry-run', stdout=out_dry)
        p_frozen.refresh_from_db()
        assert 'HEAL-001' in p_frozen.meta_title
        assert 'DRY RUN' in out_dry.getvalue()

        # 2. Aplicar filtrado por categoría
        out_apply = StringIO()
        call_command('seo_heal_metadata', '--category', category.slug, stdout=out_apply)
        p_frozen.refresh_from_db()
        p_manual.refresh_from_db()

        assert 'HEAL-001' not in p_frozen.meta_title
        assert 'Cinta Métrica' in p_frozen.meta_title
        assert 'HEAL-001' not in p_frozen.meta_description
        assert p_frozen.image_alt == 'Cinta Métrica Acero 5m Curada'
        assert p_manual.meta_title == 'Casco Certificado Manual | Bulonera Alvear'
        assert p_manual.meta_description == 'Descripción manual certificada.'

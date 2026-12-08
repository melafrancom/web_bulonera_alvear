"""Store Web Views"""
import json
import logging
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.conf import settings
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
import csv
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom.minidom import parseString

from store.models import Product, ReviewRating, CarouselImage, ProductTag
from store.web.forms import ReviewForm
from store.services import (
    ProductService, SearchService, ReviewService,
    FAQService, CarouselService, FeedService, RelatedProductService
)
from category.models import Category, SubCategory
from cart.models import CartItem
from cart.views import _cart_id

logger = logging.getLogger(__name__)

SITE_URL = settings.SITE_URL
CURRENCY = settings.CURRENCY


def store(request, category_slug=None, subcategory_slug=None):
    """Vista principal de la tienda"""
    category = None
    subcategory = None
    
    # Obtener productos base
    products = ProductService.get_all_products()
    subcategories = SubCategory.objects.all()
    
    # Filtrar por categoría si existe
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=category)
        subcategories = SubCategory.objects.filter(category=category)
        
    # Filtrar por subcategoría si existe
    if subcategory_slug:
        subcategory = get_object_or_404(SubCategory, category=category, slug=subcategory_slug)
        products = products.filter(subcategories=subcategory)
    
    # Obtener productos en oferta
    sale_products = ProductService.get_sale_products(category=category, subcategory=subcategory)
    
    # Aplicar filtros
    min_price = request.GET.get('min_price')
    max_price = request.GET.get('max_price')
    brand = request.GET.get('brand')
    sort_by = request.GET.get('sort_by', 'id')
    tags = request.GET.getlist('tags')
    
    products = ProductService.filter_products(
        products,
        min_price=min_price,
        max_price=max_price,
        brand=brand,
        sort_by=sort_by,
        tags=tags
    )
    
    sale_products = ProductService.filter_products(
        sale_products,
        min_price=min_price,
        max_price=max_price,
        brand=brand,
        sort_by=sort_by,
        tags=tags
    )
    
    # Separar productos en oferta y normales
    sale_products_for_listing = products.filter(is_on_sale=True)
    non_sale_products = products.filter(is_on_sale=False)
    
    # Combinar productos (ofertas primero)
    from itertools import chain
    combined_products = list(chain(sale_products_for_listing, non_sale_products))
    
    # Paginar
    page = request.GET.get('page', 1)
    paged_products, product_count = ProductService.get_paginated_products(combined_products, page=page)
    
    # Obtener categorías y marcas
    main_categories = Category.objects.all()
    categories = Category.objects.prefetch_related('subcategories').all()
    brands = ProductService.get_available_brands()
    
    # Agrupar productos en oferta para carrusel
    sale_products_groups = CarouselService.get_sale_products_groups(sale_products)
    
    # Pre-resolver categoría activa y lista de subcategorías para el carrusel de store.html (evita fallos de lookup en template)
    active_category = category
    if not active_category and subcategory:
        active_category = subcategory.category
    
    carousel_subcategories = active_category.subcategories.all() if active_category else None
    
    # Cargar FAQs relacionadas a la categoría o subcategoría activa (Sprint 3: Tarea 3.4)
    faqs = None
    if subcategory:
        faqs = FAQService.get_faqs_by_subcategory(subcategory.id)[:6]
    if not faqs and category:
        faqs = FAQService.get_faqs_by_category(category.id)[:6]
    if not faqs:
        from store.models import FAQ
        faqs = FAQ.objects.filter(is_active=True, subcategory__isnull=True)[:4]
    
    has_active_filters = bool(
        min_price
        or max_price
        or brand
        or tags
        or request.GET.get('category')
        or (request.GET.get('sort_by') and request.GET.get('sort_by') != 'id')
    )
    canonical_page = 1 if has_active_filters else paged_products.number

    context = {
        'faqs': faqs,
        'products': paged_products,
        'product_count': product_count,
        'min_price': min_price,
        'max_price': max_price,
        'sort_by': sort_by,
        'tags': tags,
        'available_tags': ProductTag.objects.filter(is_active=True).order_by('name'),
        'main_categories': main_categories,
        'links': categories,
        'brands': brands,
        'subcategories': subcategories,
        'category_slug': category_slug,
        'subcategory_slug': subcategory_slug,
        'current_category': category,
        'category': category,
        'current_subcategory': subcategory,
        'subcategory': subcategory,
        'active_category': active_category,
        'carousel_subcategories': carousel_subcategories,
        'sale_products_groups': sale_products_groups,
        'show_sale_carousel': not (category_slug or subcategory_slug),
        'breadcrumb_items': [
            {'name': 'Inicio', 'url': '/'},
            {'name': category.category_name, 'url': category.get_url()},
            {'name': subcategory.subcategory_name, 'url': None}
        ] if subcategory else ([
            {'name': 'Inicio', 'url': '/'},
            {'name': category.category_name, 'url': None}
        ] if category else [
            {'name': 'Inicio', 'url': '/'},
            {'name': 'Catálogo', 'url': None}
        ]),
        'robots_noindex': has_active_filters,
        'canonical_url': ProductService.build_canonical_url(
            request.path, page_number=canonical_page, request=request
        ),
    }
    
    return render(request, 'store/store.html', context)


def products_by_subcategory(request, category_slug, subcategory_slug):
    """Vista de productos por subcategoría"""
    try:
        return store(request, category_slug=category_slug, subcategory_slug=subcategory_slug)
    except Exception as e:
        logger.error(f"Error en products_by_subcategory: {e}")
        raise


def redirect_legacy_product(request, category_slug, product_slug):
    """
    Redirige permanentemente URLs legacy en 1 solo salto hacia el slug canónico vigente.
    /store/category/<cat>/product/<slug>/ -> /store/p/<slug_vigente>/
    """
    single_product, _ = ProductService.resolve_product_by_slug_or_code(
        product_slug, with_detail_relations=False
    )
    if single_product:
        return HttpResponsePermanentRedirect(single_product.get_url())
    return render(
        request,
        'store/404.html',
        {'category_slug': category_slug, 'product_slug': product_slug},
        status=404,
    )


def redirect_flat_product(request, product_slug):
    """
    Redirige la ruta plana secundaria /p/<slug>/ con HTTP 301 en 1 solo salto
    hacia la URL canónica /store/p/<slug_vigente>/, o devuelve 404 directo si no existe.
    """
    single_product, _ = ProductService.resolve_product_by_slug_or_code(
        product_slug, with_detail_relations=False
    )
    if single_product:
        return HttpResponsePermanentRedirect(single_product.get_url())
    return render(
        request,
        'store/404.html',
        {'product_slug': product_slug},
        status=404,
    )


def product_detail(request, product_slug):
    """
    Vista de detalle de producto - URL canónica plana /store/p/<slug>/.
    Redirige con 301 en 1 salto si product_slug es un placeholder legacy 'producto-<código>'
    cuyo producto vigente ya tiene slug curado.
    """
    try:
        single_product, is_canonical_slug = ProductService.resolve_product_by_slug_or_code(
            product_slug, with_detail_relations=True
        )
        if not single_product:
            logger.warning(f'Producto no encontrado: {product_slug}')
            return render(
                request,
                'store/404.html',
                {'product_slug': product_slug},
                status=404,
            )

        if not is_canonical_slug:
            return HttpResponsePermanentRedirect(single_product.get_url())
        
        # Verificar si está en el carrito
        in_cart = CartItem.objects.filter(
            cart__cart_id=_cart_id(request),
            product=single_product
        ).exists()
        
        # Obtener dimensiones disponibles
        dimensions = single_product.get_available_dimensions() if hasattr(single_product, 'get_available_dimensions') else None
        dimension_variants_json = '[]'
        
        if dimensions:
            try:
                variants = ProductService.get_dimension_variants(single_product)
                variants.append(single_product)
                dimension_variants = [
                    {
                        'diameter': str(v.diameter) if hasattr(v, 'diameter') and v.diameter else '',
                        'length': str(v.length) if hasattr(v, 'length') and v.length else '',
                        'url': v.get_url() if hasattr(v, 'get_url') else ''
                    } for v in variants if hasattr(v, 'diameter') or hasattr(v, 'length')
                ]
                dimension_variants_json = json.dumps(dimension_variants)
            except Exception as e:
                logger.error(f'Error processing dimensions for product {single_product.id}: {str(e)}')
        
        # Obtener productos en oferta
        sale_products = ProductService.get_sale_products().exclude(id=single_product.id)[:5]
        
        # Verificar si el usuario puede hacer review
        orderproduct = None
        if request.user.is_authenticated:
            orderproduct = ReviewService.user_can_review(request.user.id, single_product.id)
        
        # Obtener reviews y galería
        reviews = ReviewService.get_product_reviews(single_product.id)
        product_gallery = ProductService.get_product_gallery(single_product.id)
        
        # Obtener datos para META PIXEL
        try:
            meta_pixel_data = single_product.get_meta_pixel_data()
        except AttributeError:
            meta_pixel_data = {
                'id': str(single_product.id),
                'title': single_product.name,
                'description': single_product.description or "",
                'availability': 'in stock' if single_product.is_available and single_product.stock > 0 else 'out of stock',
                'condition': getattr(single_product, 'condition', 'new'),
                'price': f"{single_product.price:.2f}",
                'link': f"{SITE_URL}{request.path}",
                'image_link': f"{SITE_URL}{single_product.images.url}" if single_product.images and single_product.images.name else "",
                'brand': getattr(single_product, 'brand', ""),
            }
        
        # Determinar precio a mostrar
        display_price = single_product.sale_price if single_product.is_on_sale and single_product.sale_price else single_product.price
        price_str = f"{display_price:.2f}"
        
        # Actualizar precio en meta_pixel_data si hay oferta
        if single_product.is_on_sale and single_product.sale_price:
            meta_pixel_data['price'] = f"{single_product.sale_price:.2f}"
        
        # Obtener FAQs del producto y productos relacionados
        product_faqs = FAQService.get_product_faqs(single_product)
        related_products = RelatedProductService.get_related_products(single_product, limit=6)
        
        # Construir breadcrumb_items usando categoria del producto (no del URL)
        breadcrumb_items = [
            {'name': 'Inicio', 'url': '/'},
            {'name': single_product.category.category_name, 'url': single_product.category.get_url()},
            {'name': single_product.name, 'url': None},
        ]
        
        context = {
            'single_product': single_product,
            'in_cart': in_cart,
            'orderproduct': orderproduct,
            'reviews': reviews,
            'product_gallery': product_gallery,
            'meta_pixel_data': meta_pixel_data,
            'price': display_price,
            'price_str': price_str,
            'CURRENCY': CURRENCY,
            'dimensions': dimensions,
            'dimension_variants_json': dimension_variants_json,
            'sale_products': sale_products,
            'related_products': related_products,
            'product_faqs': product_faqs,
            'breadcrumb_items': breadcrumb_items,
            'canonical_url': ProductService.build_canonical_url(
                single_product.get_url(), request=request
            ),
        }
        
        return render(request, 'store/product_detail.html', context)
    
    except Exception as e:
        logger.error(f'Error en product_detail para producto {product_slug}: {str(e)}')
        return render(
            request,
            'store/error.html',
            {'error_message': 'Ha ocurrido un error al cargar el producto'},
            status=500
        )



def search(request):
    """Vista de búsqueda de productos con paginación y telemetría protegida."""
    # Soportar parámetro estándar 'q' además de 'keyword' (retrocompatibilidad)
    keyword = request.GET.get('q', request.GET.get('keyword', ''))
    sort_by = request.GET.get('sort_by', 'id')
    raw_page = request.GET.get('page', '1')

    products = SearchService.search_products(keyword)
    if sort_by == 'price_asc':
        products = products.order_by('price')
    elif sort_by == 'price_desc':
        products = products.order_by('-price')

    paged_products, product_count = ProductService.get_paginated_products(products, page=raw_page)
    is_first_page = str(raw_page).strip() in ('', '1') and paged_products.number == 1
    is_sorting = bool(request.GET.get('sort_by'))

    # Registrar telemetría solo en página 1 inicial (evita inflar métricas al paginar u ordenar)
    if is_first_page and not is_sorting and keyword and len(keyword.strip()) >= 3:
        user_agent = request.META.get('HTTP_USER_AGENT', '')
        if not SearchService.is_bot_user_agent(user_agent):
            client_ip = SearchService.extract_telemetry_client_ip(request)
            if not SearchService.is_write_rate_limited(client_ip):
                SearchService.record_search_query(
                    keyword,
                    results_count=product_count,
                    user_agent=user_agent,
                    client_ip=client_ip,
                    _skip_write_rate_limit=True,
                )
                if product_count > 0:
                    user = request.user if request.user.is_authenticated else None
                    session_key = request.session.session_key
                    if not session_key:
                        request.session.create()
                        session_key = request.session.session_key

                    SearchService.register_search_results(products, keyword, user, session_key)

    context = {
        'products': paged_products,
        'product_count': product_count,
        'keyword': keyword,
        'sort_by': sort_by,
        'robots_noindex': True,
        'canonical_url': ProductService.build_canonical_url(request.path, request=request),
    }

    return render(request, 'store/store.html', context)


@login_required(login_url='account:login')
def submit_review(request, product_id):
    """Vista para enviar review con validación BOLA y prevención de Open Redirect"""
    raw_referer = request.META.get('HTTP_REFERER')
    fallback_url = reverse('store:store')
    redirect_url = fallback_url
    if raw_referer and url_has_allowed_host_and_scheme(
        url=raw_referer,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        redirect_url = raw_referer

    if request.method == 'POST':
        # SEC-101: Verificar si el usuario compró el producto (BOLA check)
        if not ReviewService.user_can_review(request.user.id, product_id):
            messages.error(request, 'Debes haber comprado este producto para dejar una reseña.')
            return redirect(redirect_url)

        # Verificar si ya existe una review
        existing_review = ReviewService.get_user_review(request.user.id, product_id)
        
        if existing_review:
            # Actualizar review existente
            form = ReviewForm(request.POST, instance=existing_review)
            if form.is_valid():
                form.save()
                messages.success(request, 'Muchas gracias! Tu comentario ha sido actualizado.')
                return redirect(redirect_url)
        else:
            # Crear nueva review
            form = ReviewForm(request.POST)
            if form.is_valid():
                ReviewService.create_review(
                    user_id=request.user.id,
                    product_id=product_id,
                    subject=form.cleaned_data['subject'],
                    review=form.cleaned_data['review'],
                    rating=form.cleaned_data['rating'],
                    ip=request.META.get('REMOTE_ADDR', '')
                )
                messages.success(request, 'Muchas gracias! Tu comentario ha sido publicado.')
                return redirect(redirect_url)
    
    return redirect(redirect_url)


def offers(request):
    """Vista de productos en oferta"""
    sale_products = ProductService.get_sale_products()
    
    # Obtener categorías y marcas
    main_categories = Category.objects.all()
    categories = Category.objects.prefetch_related('subcategories').all()
    brands = ProductService.get_available_brands()
    
    # Paginar
    page = request.GET.get('page', 1)
    paged_products, product_count = ProductService.get_paginated_products(sale_products, page=page)
    
    has_active_filters = bool(
        request.GET.get('brand')
        or request.GET.get('min_price')
        or request.GET.get('max_price')
        or request.GET.get('tags')
        or request.GET.get('category')
        or (request.GET.get('sort_by') and request.GET.get('sort_by') != 'id')
    )
    canonical_page = 1 if has_active_filters else paged_products.number

    context = {
        'products': paged_products,
        'product_count': product_count,
        'main_categories': main_categories,
        'links': categories,
        'brands': brands,
        'is_offers_page': True,
        'title': 'Ofertas',
        'robots_noindex': has_active_filters,
        'canonical_url': ProductService.build_canonical_url(
            request.path, page_number=canonical_page, request=request
        ),
    }
    
    return render(request, 'store/store.html', context)


def faq(request):
    """Vista de FAQs generales"""
    faq_categories = FAQService.get_general_faqs()
    
    context = {
        'faq_categories': faq_categories,
        'meta_title': 'Preguntas Frecuentes | Bulonera Alvear',
        'meta_description': 'Preguntas frecuentes sobre envíos, pagos, productos y más en Bulonera Alvear'
    }
    
    return render(request, 'store/faq.html', context)


def facebook_feed(request):
    """Feed CSV para Facebook"""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="facebook_products.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['id', 'title', 'description', 'availability', 'condition', 'price', 'link', 'image_link', 'brand'])
    
    feed_data = FeedService.get_facebook_feed_data()
    for data in feed_data:
        writer.writerow([
            data.get('id'),
            data.get('title'),
            data.get('description'),
            data.get('availability'),
            data.get('condition'),
            data.get('price'),
            data.get('link'),
            data.get('image_link'),
            data.get('brand'),
        ])
    
    return response


def google_merchant_feed(request):
    """Feed XML para Google Merchant"""
    try:
        rss = Element('rss', version="2.0", attrib={'xmlns:g': "http://base.google.com/ns/1.0"})
        channel = SubElement(rss, 'channel')
        SubElement(channel, 'title').text = "Bulonera Alvear Productos"
        SubElement(channel, 'link').text = SITE_URL
        SubElement(channel, 'description').text = "Feed de productos para Google Merchant Center"
        
        feed_data = FeedService.get_google_merchant_feed_data()
        for data in feed_data:
            item = SubElement(channel, 'item')
            SubElement(item, 'g:id').text = str(data.get('code', ''))
            SubElement(item, 'title').text = data.get('title', '')
            SubElement(item, 'description').text = data.get('description', '')
            SubElement(item, 'link').text = data.get('link', '')
            SubElement(item, 'g:image_link').text = data.get('image_link', '')
            for additional_url in data.get('additional_image_links', []):
                SubElement(item, 'g:additional_image_link').text = additional_url
            SubElement(item, 'g:availability').text = data.get('availability', '')
            SubElement(item, 'g:price').text = data.get('price', '')
            SubElement(item, 'g:brand').text = data.get('brand', '')
            SubElement(item, 'g:condition').text = data.get('condition', '')
            if data.get('gtin'):
                SubElement(item, 'g:gtin').text = data['gtin']
            if data.get('mpn'):
                SubElement(item, 'g:mpn').text = data['mpn']
            if data.get('google_product_category'):
                SubElement(item, 'g:google_product_category').text = data['google_product_category']
        
        xml_str = tostring(rss, encoding='utf-8')
        pretty_xml = parseString(xml_str).toprettyxml(indent="  ")
        return HttpResponse(pretty_xml, content_type='application/xml')
    except Exception as e:
        logger.error(f"Error generando feed de Google Merchant: {e}")
        return HttpResponse("Error interno al generar el feed", content_type="text/plain", status=500)


__all__ = [
    'store',
    'products_by_subcategory',
    'redirect_legacy_product',
    'redirect_flat_product',
    'product_detail',
    'search',
    'submit_review',
    'offers',
    'faq',
    'facebook_feed',
    'google_merchant_feed',
]

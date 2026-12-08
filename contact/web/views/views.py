"""Contact Web Views"""
import logging
from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib import messages
from django.conf import settings

from contact.web.forms import ContactForm
from contact.services import ContactService, ContactRateLimited

logger = logging.getLogger(__name__)


from web_bulonera.utils import get_client_ip
from tracking.services import MetaCapiService

def contact_view(request):
    """Vista de formulario de contacto web tradicional."""
    breadcrumb_items = [
        {'name': 'Inicio', 'url': '/'},
        {'name': 'Contacto', 'url': None},
    ]
    site_url = getattr(settings, 'SITE_URL', '').rstrip('/')
    contact_path = reverse('contact:contact')
    canonical_url = (
        f"{site_url}{contact_path}"
        if site_url
        else request.build_absolute_uri(contact_path)
    )

    if request.method == 'POST':
        client_ip = get_client_ip(request)

        # 1. Chequeo de Rate Limit (Redis / LocMem)
        try:
            ContactService.check_rate_limit(client_ip)
        except ContactRateLimited:
            messages.error(
                request,
                "Has superado el límite de mensajes permitidos por hora. Por favor intenta más tarde."
            )
            form = ContactForm(request.POST)
            context = {
                'form': form,
                'whatsapp_number': getattr(settings, 'WHATSAPP_NUMBER', None),
                'breadcrumb_items': breadcrumb_items,
                'canonical_url': canonical_url,
            }
            return render(request, 'contact/contact.html', context, status=429)

        # 2. Chequeo de Honeypot Anti-Spam (trampa invisible para bots)
        honeypot_value = request.POST.get('website', '').strip()
        if honeypot_value:
            logger.info("Bot de spam interceptado vía honeypot desde IP: %s", client_ip)
            # Redirección silenciosa a éxito sin persistir ni enviar email
            return redirect(reverse('contact:contact_success'))

        form = ContactForm(request.POST)
        if form.is_valid():
            try:
                ContactService.create_contact(
                    name=form.cleaned_data['name'],
                    email=form.cleaned_data['email'],
                    contact_method=form.cleaned_data['contact_method'],
                    subject=form.cleaned_data['subject'],
                    message=form.cleaned_data['message']
                )
                
                # CAPI: Registrar evento de Lead para formulario exitoso
                # Enviar PII cifrado extraído del formulario (ADR-Tracking)
                from tracking.services import TrackingPayloadService
                extra_data = {}
                if form.cleaned_data.get('email'):
                    extra_data['em'] = TrackingPayloadService.hash_value(form.cleaned_data['email'])
                if form.cleaned_data.get('name'):
                    name_parts = form.cleaned_data['name'].strip().split(' ', 1)
                    extra_data['fn'] = TrackingPayloadService.hash_value(name_parts[0])
                    if len(name_parts) > 1:
                        extra_data['ln'] = TrackingPayloadService.hash_value(name_parts[1])
                        
                MetaCapiService.enqueue_generate_lead(request, lead_method="contact_form", extra_user_data=extra_data)

                if form.cleaned_data['contact_method'] == 'email':
                    messages.success(request, "¡Gracias por tu mensaje! Te contactaremos a la brevedad.")
                else:
                    messages.success(request, "¡Gracias por tu consulta! Nos contactaremos contigo por WhatsApp.")

                return redirect(reverse('contact:contact_success'))

            except ValueError as e:
                logger.warning("Error de validación en formulario de contacto: %s", e)
                messages.error(request, f"Error al procesar tu solicitud: {e}")
            except Exception:
                logger.error("Error inesperado en contact_view", exc_info=True)
                messages.error(request, "Ocurrió un error inesperado. Por favor intenta de nuevo más tarde.")
    else:
        form = ContactForm()

    context = {
        'form': form,
        'whatsapp_number': getattr(settings, 'WHATSAPP_NUMBER', None),
        'breadcrumb_items': breadcrumb_items,
        'canonical_url': canonical_url,
    }
    return render(request, 'contact/contact.html', context)


def contact_success(request):
    """Vista de confirmación de éxito tras enviar el formulario de contacto."""
    return render(request, 'contact/contact_success.html')


def whatsapp_lead_redirect(request):
    """
    Vista de redirección para botones flotantes de WhatsApp.
    Permite atrapar el clic, enviar evento Meta CAPI (Lead) y redirigir a WhatsApp.
    """
    import urllib.parse
    
    text = request.GET.get('text', '')
    event_id = request.GET.get('event_id')
    source = request.GET.get('source') or request.GET.get('lead_method') or 'whatsapp'
    whatsapp_number = getattr(settings, 'WHATSAPP_NUMBER', '')
    
    # CAPI: Registrar evento de Lead
    try:
        MetaCapiService.enqueue_generate_lead(request, lead_method=source, event_id=event_id)
    except Exception as e:
        logger.warning("No se pudo encolar evento CAPI en whatsapp_lead_redirect: %s", e)
    
    # Construir URL real de WhatsApp
    clean_number = "".join(filter(str.isdigit, str(whatsapp_number))) if whatsapp_number else "5493624733431"
    wa_url = f"https://wa.me/{clean_number}"
    if text:
        wa_url += f"?text={urllib.parse.quote(text)}"
        
    return redirect(wa_url)

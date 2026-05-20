"""
URL configuration for myproject project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from myproject import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('api/sessions/', views.api_sessions, name='api_sessions'),
    path('api/sessions/<str:session_id>/', views.api_session_detail, name='api_session_detail'),
    path('api/sessions/<str:session_id>/clear/', views.api_clear_messages, name='api_clear_messages'),
    path('api/chat/', views.api_chat, name='api_chat'),
    path('api/documents/', views.api_documents, name='api_documents'),
    path('api/documents/delete/', views.api_document_delete, name='api_document_delete'),
    path('api/classifier/data/',    views.api_classifier_data,    name='api_classifier_data'),
    path('api/classifier/train/',   views.api_classifier_train,   name='api_classifier_train'),
    path('api/classifier/predict/', views.api_classifier_predict, name='api_classifier_predict'),
    path('api/aura/train/',         views.api_aura_train,         name='api_aura_train'),
    path('api/aura/status/',        views.api_aura_status,        name='api_aura_status'),
    path('api/aura/predict/',       views.api_aura_predict,       name='api_aura_predict'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

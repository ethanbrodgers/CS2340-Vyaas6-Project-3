"""
URL configuration for proj3 project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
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
from django.urls import include, path
from proj3 import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path("", views.login_view, name="login"),
    path("signup/", views.signup, name="signup"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/", views.logout_view, name="logout"),
    path("", include("chatbot.urls")),
    path("documents/", include("documents.urls")),
    path("todo/", include("todo.urls")),
    path("settings/", include("settings.urls")),
    path("admin-tools/", include("admin.urls")),
    path("testing/", include("testing.urls")),
    path("map/", include("map.urls")),
]

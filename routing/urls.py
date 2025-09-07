from django.urls import path

from . import views


urlpatterns = [
    #path('route-fuel.csv/', RouteFuelView.as_view(), name='route-fuel.csv'),
    path('', views.route_view, name='route_view'),
    path('error/', views.error_view, name='error_view'),
]

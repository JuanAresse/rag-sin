# Aplicación modular con indexación como tarea aparte

El asistente se desplegará como una aplicación modular. La ingesta y la indexación se ejecutarán como una tarea aparte del flujo que responde consultas. Elegimos esta estructura para poder probar y ejecutar ambos flujos por separado con una sola aplicación que atienda consultas.

## Alternativa considerada

Dos servicios desplegados de forma independiente permitirían asignarles recursos y publicar cambios por separado. Esa opción añade coordinación entre despliegues y entre el proceso que publica el índice y el que lo consulta.

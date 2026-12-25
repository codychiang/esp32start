idf_component_register(SRCS "main.c" "cf_audio.c" "cf_wifi.c"
                       INCLUDE_DIRS "."
                       PRIV_REQUIRES esp_driver_i2s esp_driver_gpio esp_wifi esp_netif esp_event nvs_flash)

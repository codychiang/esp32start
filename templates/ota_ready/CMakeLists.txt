cmake_minimum_required(VERSION 3.16)
# 每次发布新版本请修改这里, ChipForge OTA 页会显示前后版本
set(PROJECT_VER "1.0.0")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(ota_ready)

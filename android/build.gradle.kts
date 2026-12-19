plugins {
    id("com.android.application") version "8.11.1" apply false
    id("org.jetbrains.kotlin.android") version "2.2.0" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.2.0" apply false
    // Chaquopy：把 Python 解释器打进 APK，直接跑仓库里的 sppb_core，避免重写算法
    id("com.chaquo.python") version "17.2.0" apply false
}

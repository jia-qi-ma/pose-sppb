plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    // Chaquopy（见根 build.gradle.kts 注释）：src/main/python/sppb_core 直接用 Python 跑
    id("com.chaquo.python")
}

android {
    namespace = "com.sppb.assistant"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.sppb.assistant"
        minSdk = 26
        targetSdk = 36
        versionCode = 5
        versionName = "0.3.0"

        // Chaquopy 只读取 defaultConfig 的 ABI。手机单架构构建加 -PsppbArm64Only=true。
        // MediaPipe 0.10.35 的原生库随 tasks-core 分发，两种 ABI 均包含检测库。
        ndk {
            abiFilters += "arm64-v8a"
            if (providers.gradleProperty("sppbArm64Only").orNull != "true") abiFilters += "x86_64"
        }
    }

    // ---- Chaquopy：Python 运行时与第三方包 --------------------------------
    chaquopy {
        defaultConfig {
            // 编译机的 Python 必须是 3.12（与本机 3.12.10 一致）
            version = "3.12"
            val localPython = rootProject.file("../.venv/Scripts/python.exe")
            val python = providers.gradleProperty("sppbPython").orNull
            if (python != null) buildPython(python)
            else if (localPython.isFile) buildPython(localPython.absolutePath)
            pip {
                // sppb_core 只依赖 numpy 与标准库（已确认：无 scipy / 无 cv2）
                install("numpy")
            }
        }
    }

    buildTypes {
        debug {
            // 同一模拟器可单独验证评分，不覆盖已有评估。
            if (providers.gradleProperty("sppbIsolatedTest").orNull == "true") applicationIdSuffix = ".verify"
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = false
            // 正式发布的签名由发布环境提供。
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
        // 本地试用包不含 debug 自检组件、前台服务或调试权限。使用开发签名，独立安装。
        create("localTest") {
            initWith(getByName("release"))
            applicationIdSuffix = ".trial"
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlin {
        compilerOptions {
            jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        }
    }

    buildFeatures {
        compose = true
    }

    // R1（docs/ANDROID-PORT.md §7）：tasks-vision 与 mediapipe-tasks-core 可能各带一份
    // libmediapipe_tasks_core.so，合并时冲突。这里 pickFirst 兜底。
    packaging {
        jniLibs {
            pickFirsts += "**/libmediapipe_tasks_core.so"
            pickFirsts += "**/libmediapipe_jni.so"
        }
    }
}

dependencies {
    // MediaPipe Tasks Vision —— 与 PC 版同一份 pose_landmarker_lite.task
    implementation("com.google.mediapipe:tasks-vision:0.10.35")

    // CameraX：预览 + ImageAnalysis 逐帧回调
    val camerax = "1.4.2"
    implementation("androidx.camera:camera-core:$camerax")
    implementation("androidx.camera:camera-camera2:$camerax")
    implementation("androidx.camera:camera-lifecycle:$camerax")
    implementation("androidx.camera:camera-view:$camerax")

    // Compose
    val composeBom = platform("androidx.compose:compose-bom:2025.09.00")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.runtime:runtime")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.4")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.4")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.4")

    implementation("androidx.core:core-ktx:1.15.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")

    testImplementation("junit:junit:4.13.2")
    // android.jar 里的 org.json 只有抛异常的桩，单测必须用真实现
    testImplementation("org.json:json:20231013")
}

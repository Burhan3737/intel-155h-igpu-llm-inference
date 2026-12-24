@echo off
rem Builds ggml-vulkan.dll of llama.cpp b13683 with all patches of this folder. It needs no Vulkan SDK, no download and no
rem administrator rights, installs nothing, and writes only below engines\.
rem
rem   cmd /c engines\patches\build.cmd ram     only the RAM test, a few seconds
rem   cmd /c engines\patches\build.cmd         everything
rem
rem THE BUILD USES EVERY PROCESSOR CORE. Never run it beside a benchmark. It refuses to start while engines\IN-USE.txt exists.
rem
rem Results: engines\src\ram-read\ram-read.exe
rem          engines\llama.cpp-b13683-own\, a copy of the official Vulkan folder in which only ggml-vulkan.dll is ours
rem          engines\build\b13683\t\test-backend-ops.exe, llama.cpp's own check of single GPU steps
rem engines\src\ stays unchanged. Another call takes a fresh copy of the source with the current patches, but compiles only what
rem has changed. To start from nothing, delete engines\build\b13683\ first.
setlocal
set "P=%~dp0"
for %%I in ("%P%..") do set "E=%%~fI"
set "S=%E%\src"
set "B=%E%\build\b13683"
set "OFFICIAL=%E%\llama.cpp-b13683-vulkan"
set "OUT=%E%\llama.cpp-b13683-own"

if exist "%E%\IN-USE.txt" (
    echo Refused: an engine is in use, see engines\IN-USE.txt
    exit /b 1
)
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
where cl >nul 2>nul || (
    echo The Microsoft compiler was not found
    exit /b 1
)
if not exist "%B%\tmp" mkdir "%B%\tmp"
set "TEMP=%B%\tmp"
set "TMP=%B%\tmp"
set "CC=cl"
set "CXX=cl"
rem Keeps git from taking a repository further up for the home of the source. Then it would skip every patch without a word.
set "GIT_CEILING_DIRECTORIES=%B%"

echo == RAM test
cl /nologo /std:c++17 /O2 /arch:AVX2 /EHsc /Fo"%B%\tmp\ram-read.obj" /Fe"%S%\ram-read\ram-read.exe" "%S%\ram-read\ram-read.cpp" || exit /b 1
if /i "%~1"=="ram" exit /b 0

echo == 1 of 5: a fresh copy of the source, with the patches
robocopy "%S%\llama.cpp-b13683\src" "%B%\src" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 exit /b 1
cd /d "%B%\src" || exit /b 1
for %%I in ("%P%*.patch") do (
    git -c core.autocrlf=false apply -p1 --recount "%%~fI" || (
        echo Does not apply: %%~nxI
        exit /b 1
    )
    echo %%~nxI
)
for %%V in (GGML_VK_MMV_MAX_COLS GGML_VK_RM_KQ_INT GGML_VK_GDN_DIRECT_STATE) do (
    findstr /c:"%%V" ggml\src\ggml-vulkan\ggml-vulkan.cpp >nul || (
        echo The patch with %%V was not applied
        exit /b 1
    )
)

echo == 2 of 5: the import library for vulkan-1.dll, which came with the graphics driver
rem ggml asks the driver for most functions while it runs. Names that nobody needs do no harm here. If the linker misses another
rem vk... function in step 4, add its name.
(
    echo LIBRARY vulkan-1.dll
    echo EXPORTS
    for %%F in (
        vkGetInstanceProcAddr vkGetDeviceProcAddr vkCreateInstance vkDestroyInstance vkEnumerateInstanceVersion
        vkEnumerateInstanceExtensionProperties vkEnumerateInstanceLayerProperties vkEnumerateDeviceExtensionProperties
        vkEnumeratePhysicalDevices vkGetPhysicalDeviceProperties vkGetPhysicalDeviceProperties2 vkGetPhysicalDeviceFeatures
        vkGetPhysicalDeviceFeatures2 vkGetPhysicalDeviceMemoryProperties vkGetPhysicalDeviceMemoryProperties2
        vkGetPhysicalDeviceQueueFamilyProperties vkCreateDevice vkDestroyDevice vkGetDeviceQueue vkQueueSubmit vkQueueSubmit2
        vkCmdCopyBuffer vkCmdFillBuffer vkCmdUpdateBuffer vkCmdPipelineBarrier vkCmdPipelineBarrier2 vkCmdDispatch
        vkCmdPushConstants vkCmdBindPipeline vkCmdBindDescriptorSets vkCmdWriteTimestamp vkCmdWriteTimestamp2
        vkWaitForFences vkResetFences vkWaitSemaphores vkSignalSemaphore vkMapMemory vkUnmapMemory
    ) do echo %%F
) > "%B%\vulkan-1.def"
lib /nologo /def:"%B%\vulkan-1.def" /machine:x64 /out:"%B%\vulkan-1.lib" || exit /b 1

echo == 3 of 5: configure
set "BF=%B:\=/%"
set "SF=%S:\=/%"
cmake -S "%BF%/src" -B "%BF%/b" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DBUILD_SHARED_LIBS=ON -DGGML_VULKAN=ON -DGGML_NATIVE=OFF -DGGML_CPU=OFF -DGGML_BACKEND_DL=ON ^
    -DLLAMA_BUILD_COMMON=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF ^
    -DLLAMA_BUILD_APP=OFF -DLLAMA_USE_PREBUILT_UI=OFF ^
    -DVulkan_INCLUDE_DIR="%SF%/vulkan-headers-1.4.357/src/include" -DVulkan_LIBRARY="%BF%/vulkan-1.lib" ^
    -DGGML_VULKAN_SHADERC_SOURCE_DIR="%SF%/shaderc-2026.4/src" || exit /b 1

echo == 4 of 5: build the DLL
cmake --build "%BF%/b" --target ggml-vulkan ggml || exit /b 1

echo == 5 of 5: the engine folder, and the check of single GPU steps
robocopy "%OFFICIAL%" "%OUT%" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 exit /b 1
copy /y "%B%\b\bin\ggml-vulkan.dll" "%OUT%\" >nul || exit /b 1
if not exist "%B%\t" mkdir "%B%\t"
cl /nologo /std:c++17 /O2 /EHsc /MD /MP /utf-8 /bigobj /I "%B%\src\ggml\include" /Fo"%B%\t\\" /Fe"%B%\t\test-backend-ops.exe" ^
    "%B%\src\tests\test-backend-ops\*.cpp" /link "%B%\b\ggml\src\ggml.lib" "%B%\b\ggml\src\ggml-base.lib" || (
    echo The DLL is ready, but llama.cpp's own check did not compile
)
certutil -hashfile "%OUT%\ggml-vulkan.dll" SHA256
echo Ready: %OUT%

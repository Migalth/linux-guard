/* Optional low-level byte primitive for Linux Guard.
 * This is an accelerator utility, NOT an antivirus/signature engine.
 */
#include <stddef.h>
#include <stdint.h>

#if defined(__x86_64__) && defined(LG_USE_ASM)
extern size_t lg_count_byte_asm(const unsigned char *data, size_t len, unsigned char value);
#endif

size_t lg_count_byte(const unsigned char *data, size_t len, unsigned char value) {
    if (data == NULL || len == 0) return 0;
#if defined(__x86_64__) && defined(LG_USE_ASM)
    return lg_count_byte_asm(data, len, value);
#else
    size_t count = 0;
    for (size_t i = 0; i < len; ++i) count += (data[i] == value);
    return count;
#endif
}

const char *lg_native_backend(void) {
#if defined(__x86_64__) && defined(LG_USE_ASM)
    return "x86_64-assembly";
#elif defined(__x86_64__)
    return "x86_64-c-fallback";
#else
    return "portable-c";
#endif
}

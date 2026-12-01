; System V AMD64 ABI: size_t lg_count_byte_asm(const unsigned char *data,
;                                              size_t len, unsigned char value)
; rdi=data, rsi=len, rdx=value; result rax.
; Simple unrolled scalar loop; deliberately avoids ISA-specific SIMD requirements.
section .text
global lg_count_byte_asm
lg_count_byte_asm:
    xor     r8, r8              ; count
    xor     rcx, rcx            ; index
    movzx   edx, dl             ; normalize target byte
.loop8:
    cmp     rsi, 8
    jb      .tail
    cmp     byte [rdi + rcx], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 1], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 2], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 3], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 4], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 5], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 6], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    cmp     byte [rdi + rcx + 7], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    add     rcx, 8
    sub     rsi, 8
    jmp     .loop8
.tail:
    test    rsi, rsi
    jz      .done
.loop1:
    cmp     byte [rdi + rcx], dl
    sete    al
    movzx   eax, al
    add     r8, rax
    inc     rcx
    dec     rsi
    jnz     .loop1
.done:
    mov     rax, r8
    ret

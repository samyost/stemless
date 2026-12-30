/*
 * SPDX-License-Identifier: MIT
 *
 * The C library of the SDK copies byte by byte. This copies four bytes at a
 * time, and it takes the place of memcpy() for the whole program.
 */

#include <stddef.h>
#include <stdint.h>

/* The processor can read and write words at each address of the memory */
struct word {
	uint32_t v;
} __attribute__((packed, may_alias));

void *memcpy(void *restrict to, const void *restrict from, size_t n)
{
	uint8_t *d = to;
	const uint8_t *s = from;

	while (n && (uintptr_t)d & 3u) {
		*d++ = *s++;
		n--;
	}
	for (; n >= 16; n -= 16, d += 16, s += 16) {
		const uint32_t a = ((const struct word *)s)[0].v, b = ((const struct word *)s)[1].v;
		const uint32_t c = ((const struct word *)s)[2].v, e = ((const struct word *)s)[3].v;

		((struct word *)d)[0].v = a;
		((struct word *)d)[1].v = b;
		((struct word *)d)[2].v = c;
		((struct word *)d)[3].v = e;
	}
	for (; n >= 4; n -= 4, d += 4, s += 4) {
		((struct word *)d)->v = ((const struct word *)s)->v;
	}
	while (n--) {
		*d++ = *s++;
	}
	return to;
}

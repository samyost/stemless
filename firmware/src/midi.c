/*
 * SPDX-License-Identifier: MIT
 *
 * The SP-1 as a USB MIDI device, next to the serial port for the page: a
 * program on a computer or on a phone plays the four sounds, and so does a
 * keyboard at this computer. What each message does: core_midi() in core.c.
 *
 * This is USB MIDI 1.0, because all systems know it. The class of Zephyr has
 * only MIDI 2.0. The SP-1 never sends anything here, but it has the way back
 * too: some systems expect both.
 */

#include <zephyr/drivers/usb/udc.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/usb/usb_ch9.h>
#include <zephyr/usb/usbd.h>

#include "midi.h"
#include "synth.h"

#define PACKET		64

/* Audio class: the kinds of interfaces and descriptors that MIDI uses */
#define SUB_CONTROL	0x01
#define SUB_MIDI	0x03
#define HEADER		0x01
#define JACK_IN		0x02
#define JACK_OUT	0x03
#define EP_GENERAL	0x01
#define EMBEDDED	0x01
#define EXTERNAL	0x02

struct head {			/* of all descriptors that belong to the class */
	uint8_t length, type, subtype;
} __packed;

struct jack_in {
	struct head h;
	uint8_t kind, id, name;
} __packed;

struct jack_out {
	struct head h;
	uint8_t kind, id, inputs, source, source_pin, name;
} __packed;

struct audio_ep {		/* two bytes more than a normal one */
	struct usb_ep_descriptor ep;
	uint8_t refresh, synch;
} __packed;

struct ep_jacks {
	struct head h;
	uint8_t jacks, id;
} __packed;

#define HEAD(what, sub)	{ .length = sizeof(struct what), .type = USB_DESC_CS_INTERFACE, .subtype = (sub) }
#define EP(address)                                                                                \
	{                                                                                          \
		.ep = { .bLength = sizeof(struct audio_ep), .bDescriptorType = USB_DESC_ENDPOINT,   \
			.bEndpointAddress = (address), .bmAttributes = USB_EP_TYPE_BULK,           \
			.wMaxPacketSize = sys_cpu_to_le16(PACKET) },                               \
	}
#define EP_JACK(number)                                                                            \
	{                                                                                          \
		.h = { .length = sizeof(struct ep_jacks), .type = USB_DESC_CS_ENDPOINT, .subtype = EP_GENERAL }, \
		.jacks = 1, .id = (number),                                                        \
	}

struct ac_header {
	struct head h;
	uint16_t version, total;
	uint8_t count, interface;
} __packed;

struct ms_header {
	struct head h;
	uint16_t version, total;
} __packed;

/* From the computer: endpoint, jack 1, jack 2 = the synth. And the way back: jack 3, jack 4, endpoint */
static struct {
	struct usb_association_descriptor both;
	struct usb_if_descriptor control;
	struct ac_header control_head;
	struct usb_if_descriptor midi;
	struct ms_header midi_head;
	struct jack_in in1;
	struct jack_out out2;
	struct jack_in in3;
	struct jack_out out4;
	struct audio_ep to_us;
	struct ep_jacks to_us_jack;
	struct audio_ep from_us;
	struct ep_jacks from_us_jack;
} __packed desc = {
	.both = {
		.bLength = sizeof(desc.both),
		.bDescriptorType = USB_DESC_INTERFACE_ASSOC,
		.bInterfaceCount = 2,
		.bFunctionClass = USB_BCC_AUDIO,
		.bFunctionSubClass = SUB_MIDI,
	},
	.control = {
		.bLength = sizeof(desc.control),
		.bDescriptorType = USB_DESC_INTERFACE,
		.bInterfaceClass = USB_BCC_AUDIO,
		.bInterfaceSubClass = SUB_CONTROL,
	},
	.control_head = {
		.h = HEAD(ac_header, HEADER),
		.version = sys_cpu_to_le16(0x0100),
		.total = sys_cpu_to_le16(sizeof(struct ac_header)),
		.count = 1,		/* .interface: see init() */
	},
	.midi = {
		.bLength = sizeof(desc.midi),
		.bDescriptorType = USB_DESC_INTERFACE,
		.bInterfaceNumber = 1,
		.bNumEndpoints = 2,
		.bInterfaceClass = USB_BCC_AUDIO,
		.bInterfaceSubClass = SUB_MIDI,
	},
	.midi_head = {
		.h = HEAD(ms_header, HEADER),
		.version = sys_cpu_to_le16(0x0100),
		.total = sys_cpu_to_le16(sizeof(struct ms_header) + 2 * sizeof(struct jack_in) + 2 * sizeof(struct jack_out) +
					 2 * sizeof(struct audio_ep) + 2 * sizeof(struct ep_jacks)),
	},
	.in1 = { .h = HEAD(jack_in, JACK_IN), .kind = EMBEDDED, .id = 1 },
	.out2 = { .h = HEAD(jack_out, JACK_OUT), .kind = EXTERNAL, .id = 2, .inputs = 1, .source = 1, .source_pin = 1 },
	.in3 = { .h = HEAD(jack_in, JACK_IN), .kind = EXTERNAL, .id = 3 },
	.out4 = { .h = HEAD(jack_out, JACK_OUT), .kind = EMBEDDED, .id = 4, .inputs = 1, .source = 3, .source_pin = 1 },
	.to_us = EP(0x01),
	.to_us_jack = EP_JACK(1),
	.from_us = EP(0x81),
	.from_us_jack = EP_JACK(4),
};

static const void *const list[] = {
	&desc.both, &desc.control, &desc.control_head, &desc.midi, &desc.midi_head, &desc.in1, &desc.out2,
	&desc.in3, &desc.out4, &desc.to_us, &desc.to_us_jack, &desc.from_us, &desc.from_us_jack, NULL,
};

UDC_BUF_POOL_DEFINE(midi_pool, 1, PACKET, sizeof(struct udc_buf_info), NULL);
static atomic_t on;

/* The next packet from the computer can come */
static void listen(struct usbd_class_data *const c)
{
	struct net_buf *buf = net_buf_alloc(&midi_pool, K_NO_WAIT);

	if (buf == NULL) {
		return;			/* it waits already */
	}
	udc_get_buf_info(buf)->ep = desc.to_us.ep.bEndpointAddress;
	if (usbd_ep_enqueue(c, buf)) {
		net_buf_unref(buf);
	}
}

/* Keys, the pedal, "all off". Everything else (wheels, clock) would only fill the queue */
static bool wanted(const uint8_t *m)
{
	const uint8_t kind = m[1] >> 4;

	return kind == (m[0] & 15) && (kind == 8 || kind == 9 || (kind == 11 && (m[2] == 64 || m[2] == 120 || m[2] == 123)));
}

static int request(struct usbd_class_data *const c, struct net_buf *buf, int err)
{
	if (udc_get_buf_info(buf)->ep == desc.to_us.ep.bEndpointAddress && err == 0) {
		/* Four bytes for each message: what kind it is, and then the message itself */
		for (uint16_t i = 0; i + 4 <= buf->len; i += 4) {
			const uint8_t *m = buf->data + i;

			if (wanted(m)) {
				(void)synth_post(M_MIDI, m[1], (m[2] & 127) | (m[3] & 127) << 7);
			}
		}
	}
	net_buf_unref(buf);
	if (atomic_get(&on)) {
		listen(c);
	}
	return 0;
}

static void enable(struct usbd_class_data *const c)
{
	atomic_set(&on, 1);
	listen(c);
}

static void disable(struct usbd_class_data *const c)
{
	ARG_UNUSED(c);
	atomic_set(&on, 0);
	midi_closed();
}

static int init(struct usbd_class_data *const c)
{
	ARG_UNUSED(c);
	desc.control_head.interface = desc.midi.bInterfaceNumber;	/* it has its number now */
	return 0;
}

static void *get_desc(struct usbd_class_data *const c, const enum usbd_speed speed)
{
	ARG_UNUSED(c);
	return speed == USBD_SPEED_FS ? (void *)list : NULL;
}

static const struct usbd_class_api api = {
	.request = request,
	.enable = enable,
	.disable = disable,
	.init = init,
	.get_desc = get_desc,
};

/* After the serial port in the alphabet: that one must keep its place, because a computer remembers it */
USBD_DEFINE_CLASS(sl_midi, &api, NULL, NULL);

/* Windows takes the name of the port from here. Without it, a device with two
 * functions can have a port with a name that says nothing
 */
void midi_name(uint8_t string)
{
	desc.both.iFunction = string;
	desc.control.iInterface = string;
	desc.midi.iInterface = string;
}

/* The computer is gone: no key stays down */
void midi_closed(void)
{
	(void)synth_post(M_MIDI, 255, 0);
}

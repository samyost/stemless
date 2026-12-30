/*
 * SPDX-License-Identifier: MIT
 *
 * After usb.c of SP-Mix, Copyright (c) 2026 chillingartist, without its audio
 * part. See NOTICE.md.
 */

#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/usb/usbd.h>
#include <nrf.h>

#include "link.h"
#include "midi.h"
#include "usb.h"

/* pid.codes keeps 1209:0001 to 1209:0010 for tests at home. A product that is
 * sold or given away needs its own number.
 */
#define VID		0x1209
#define PID		0x0004
#define BCD_DEVICE	0x0052
/* bMaxPower in 2 mA units: 100 mA, which each port allows */
#define MAX_POWER_2MA	50

USBD_DEVICE_DEFINE(sl_usbd, DEVICE_DT_GET(DT_NODELABEL(zephyr_udc0)), VID, PID);
USBD_DESC_LANG_DEFINE(sl_lang);
USBD_DESC_MANUFACTURER_DEFINE(sl_mfr, "stemless");
USBD_DESC_PRODUCT_DEFINE(sl_product, "Stemless SP-1");
USBD_DESC_SERIAL_NUMBER_DEFINE(sl_sn);
USBD_DESC_CONFIG_DEFINE(sl_cfg_desc, "Stemless");
USBD_CONFIGURATION_DEFINE(sl_config, 0, MAX_POWER_2MA, &sl_cfg_desc);

static atomic_t configured, power_seen;
static atomic_val_t before;		/* as it was when the computer went to sleep */

static void msg_cb(struct usbd_context *const ctx, const struct usbd_msg *msg)
{
	switch (msg->type) {
	case USBD_MSG_VBUS_READY:
		atomic_set(&power_seen, 1);
		if (usbd_can_detect_vbus(ctx)) {
			(void)usbd_enable(ctx);
		}
		break;
	case USBD_MSG_VBUS_REMOVED:
		atomic_set(&power_seen, 0);
		atomic_set(&configured, 0);
		link_closed();
		midi_closed();
		if (usbd_can_detect_vbus(ctx)) {
			(void)usbd_disable(ctx);
		}
		break;
	case USBD_MSG_RESET:
		before = 0;
		atomic_set(&configured, 0);
		link_closed();
		midi_closed();
		break;
	case USBD_MSG_SUSPEND:
		before = atomic_set(&configured, 0);
		link_closed();
		midi_closed();
		break;
	case USBD_MSG_RESUME:
		atomic_set(&configured, before);
		if (before) {
			/* The page may still have the port open */
			link_line_state();
		}
		break;
	case USBD_MSG_CONFIGURATION:
		atomic_set(&configured, msg->status != 0);
		break;
	case USBD_MSG_CDC_ACM_CONTROL_LINE_STATE:
		link_line_state();
		break;
	default:
		break;
	}
}

int usb_init(void)
{
	int err;

	err = usbd_add_descriptor(&sl_usbd, &sl_lang);
	err |= usbd_add_descriptor(&sl_usbd, &sl_mfr);
	err |= usbd_add_descriptor(&sl_usbd, &sl_product);
	err |= usbd_add_descriptor(&sl_usbd, &sl_sn);
	if (err) {
		return -EIO;
	}
	midi_name(usbd_str_desc_get_idx(&sl_product));
	err = usbd_add_configuration(&sl_usbd, USBD_SPEED_FS, &sl_config);
	if (err) {
		return err;
	}
	err = usbd_register_all_classes(&sl_usbd, USBD_SPEED_FS, 1, NULL);
	if (err) {
		return err;
	}
	/* Class information is in the interface association descriptor */
	(void)usbd_device_set_code_triple(&sl_usbd, USBD_SPEED_FS, USB_BCC_MISCELLANEOUS, 0x02, 0x01);
	(void)usbd_device_set_bcd_device(&sl_usbd, BCD_DEVICE);
	usbd_self_powered(&sl_usbd, false);

	err = usbd_msg_register_cb(&sl_usbd, msg_cb);
	if (err) {
		return err;
	}
	err = usbd_init(&sl_usbd);
	if (err) {
		return err;
	}
	if (!usbd_can_detect_vbus(&sl_usbd)) {
		return usbd_enable(&sl_usbd);
	}
	return 0;
}

/* The power and the clock of the chip share one interrupt and one register that
 * turns their interrupts on. The function of nrfx for the clock takes away each
 * event that it finds there, and turns its interrupt off. So "the cable is in"
 * and "the cable is out" could get lost for good, if one of them came just before
 * it. It does not see them while their interrupts are off, and after that the
 * interrupt comes again. The linker puts this function in its place.
 */
#define CABLE	(POWER_INTENSET_USBDETECTED_Msk | POWER_INTENSET_USBREMOVED_Msk | POWER_INTENSET_USBPWRRDY_Msk)

void __real_nrfx_clock_irq_handler(void);

void __wrap_nrfx_clock_irq_handler(void)
{
	const uint32_t cable = NRF_POWER->INTENSET & CABLE;

	NRF_POWER->INTENCLR = cable;
	__real_nrfx_clock_irq_handler();
	NRF_POWER->INTENSET = cable;
}

/* Once each second. The chip tells us with two events that the cable is in. If
 * the bootloader has already used them up, make them again.
 */
void usb_watch(void)
{
	static bool twice;

	if (!(NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk) || atomic_get(&power_seen)) {
		twice = false;
	} else if (!twice) {
		twice = true;
	} else {
		NRF_POWER->EVENTS_USBDETECTED = 1;
		NRF_POWER->EVENTS_USBPWRRDY = 1;
		twice = false;
	}
}

bool usb_configured(void)
{
	return atomic_get(&configured) != 0;
}

void usb_shutdown(void)
{
	atomic_set(&configured, 0);
	(void)usbd_disable(&sl_usbd);
}

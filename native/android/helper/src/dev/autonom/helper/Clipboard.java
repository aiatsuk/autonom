package dev.autonom.helper;

import android.content.ClipData;
import android.os.IBinder;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;

/**
 * The device clipboard, through the system clipboard service as the shell
 * user (package {@code com.android.shell}).
 *
 * <p>Android lets the shell write the clipboard, and read it from the
 * background: the shell holds {@code READ_CLIPBOARD_IN_BACKGROUND}, which
 * the "only the focused app reads the clipboard" rule of Android 10 lets
 * through. {@code cmd clipboard} is missing on most builds (API 36 and 37
 * answer "No shell command implementation."), so this is the way in.
 *
 * <p>{@code IClipboard} is hidden and its arguments change between releases:
 * {@code (clip, package)} on Android 8 and 9, a user id since 10, an
 * attribution tag since 11, a device id since 14. AIDL has no overloads, so
 * each method is found by name and its arguments are filled by type: the
 * clip, the first String is the calling package and a later one the
 * attribution tag (null), the first int the user (0) and the second the
 * device ({@code Context.DEVICE_ID_DEFAULT}, 0). Any other parameter is
 * refused as {@code clipboard_unsupported} with the signature in the message.
 */
final class Clipboard {
    static final String SHELL_PACKAGE = "com.android.shell";
    static final String LABEL = "autonom";
    static final int USER_ID = 0;
    static final int DEVICE_ID_DEFAULT = 0;

    private Clipboard() {
    }

    /** Replaces the primary clip with {@code text} as plain text. */
    static void set(String text) throws HelperError {
        call("setPrimaryClip", ClipData.newPlainText(LABEL, text));
    }

    /**
     * The text of the primary clip: null when the clipboard is empty or its
     * first item has no text (a URI or an intent only).
     */
    static String get() throws HelperError {
        Object clip = call("getPrimaryClip", null);
        if (!(clip instanceof ClipData) || ((ClipData) clip).getItemCount() == 0) {
            return null;
        }
        ClipData.Item item = ((ClipData) clip).getItemAt(0);
        CharSequence text = item.getText();
        if (text == null && item.getHtmlText() != null) {
            text = item.getHtmlText();
        }
        return text == null ? null : text.toString();
    }

    private static Object call(String name, ClipData clip) throws HelperError {
        Object service = service();
        Method method = find(service, name);
        Object[] values = arguments(method, clip);
        try {
            return method.invoke(service, values);
        } catch (InvocationTargetException e) {
            Throwable cause = e.getCause() != null ? e.getCause() : e;
            if (cause instanceof SecurityException) {
                throw new HelperError("clipboard_denied",
                        "The clipboard service refused " + name + ": " + cause.getMessage());
            }
            throw new HelperError("clipboard_failed",
                    name + " failed: " + cause.getClass().getName() + ": " + cause.getMessage());
        } catch (IllegalAccessException | IllegalArgumentException e) {
            throw new HelperError("clipboard_unsupported",
                    name + " could not be called: " + e.getClass().getName() + ": " + e.getMessage());
        }
    }

    private static Object service() throws HelperError {
        try {
            Method getService = Class.forName("android.os.ServiceManager")
                    .getMethod("getService", String.class);
            IBinder binder = (IBinder) getService.invoke(null, "clipboard");
            if (binder == null) {
                throw new HelperError("clipboard_unsupported", "This device has no clipboard service");
            }
            Method asInterface = Class.forName("android.content.IClipboard$Stub")
                    .getMethod("asInterface", IBinder.class);
            Object service = asInterface.invoke(null, binder);
            if (service == null) {
                throw new HelperError("clipboard_unsupported", "The clipboard service has no IClipboard");
            }
            return service;
        } catch (InvocationTargetException e) {
            Throwable cause = e.getCause() != null ? e.getCause() : e;
            throw new HelperError("clipboard_unsupported",
                    "The clipboard service could not be reached: " + cause.getClass().getName()
                            + ": " + cause.getMessage());
        } catch (ReflectiveOperationException | RuntimeException e) {
            throw new HelperError("clipboard_unsupported",
                    "The clipboard service could not be reached: " + e.getClass().getName()
                            + ": " + e.getMessage());
        }
    }

    private static Method find(Object service, String name) throws HelperError {
        for (Method method : service.getClass().getMethods()) {
            if (method.getName().equals(name)) {
                return method;
            }
        }
        throw new HelperError("clipboard_unsupported", "IClipboard has no " + name);
    }

    private static Object[] arguments(Method method, ClipData clip) throws HelperError {
        Class<?>[] types = method.getParameterTypes();
        Object[] values = new Object[types.length];
        int strings = 0;
        int ints = 0;
        for (int i = 0; i < types.length; i++) {
            Class<?> type = types[i];
            if (type == ClipData.class && clip != null) {
                values[i] = clip;
            } else if (type == String.class) {
                values[i] = strings++ == 0 ? SHELL_PACKAGE : null;
            } else if (type == int.class && ints < 2) {
                values[i] = ints++ == 0 ? USER_ID : DEVICE_ID_DEFAULT;
            } else {
                throw new HelperError("clipboard_unsupported",
                        "Unknown IClipboard signature " + signature(method));
            }
        }
        return values;
    }

    private static String signature(Method method) {
        StringBuilder text = new StringBuilder(method.getName()).append('(');
        Class<?>[] types = method.getParameterTypes();
        for (int i = 0; i < types.length; i++) {
            text.append(i == 0 ? "" : ", ").append(types[i].getSimpleName());
        }
        return text.append(')').toString();
    }
}

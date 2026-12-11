package dev.deathui.diagnostics;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLExt;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.view.Surface;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Isolate encoder input Surface + EGL from Camera and third-party applications.
 * No file writes, network, system changes or signature modifications.
 */
public final class EncoderSurfaceProbe {
    private static final int W = 320, H = 240, FPS = 30;
    private static final int RECORDABLE_ANDROID = 0x3142;
    private static final int FRAME_COUNT = 30;
    private static final int MAX_ENCODED_BYTES = 16 * 1024 * 1024;
    private static void check(boolean ok, String stage) {
        if (!ok) throw new IllegalStateException(stage + " EGL=0x" + Integer.toHexString(EGL14.eglGetError()));
    }
    private static final class AccessUnit {
        final byte[] data;
        final long pts;

        AccessUnit(ByteBuffer source, MediaCodec.BufferInfo info) {
            ByteBuffer window = source.duplicate();
            window.position(info.offset);
            window.limit(info.offset + info.size);
            data = new byte[info.size];
            window.get(data);
            pts = info.presentationTimeUs;
        }
    }

    private static final class Output {
        final List<AccessUnit> units;
        MediaFormat format;

        Output(boolean decode) {
            units = decode ? new ArrayList<AccessUnit>() : null;
        }

        int frames, config;
        boolean eos;
        long bytes;
        long prevPts = Long.MIN_VALUE;
        final MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        void drain(MediaCodec c, long waitUs) {
            for (int n = 0; n < 128; n++) {
                int i = c.dequeueOutputBuffer(info, n == 0 ? waitUs : 0);
                if (i == MediaCodec.INFO_TRY_AGAIN_LATER) return;
                if (i == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    format = c.getOutputFormat();
                    System.out.println("FORMAT " + format);
                    continue;
                }
                if (i < 0) continue;
                try {
                    if ((info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0) config++;
                    else if (info.size > 0) {
                        if (info.presentationTimeUs < prevPts)
                            System.out.println("Nonmonotonic output PTS (may be reordered video)");
                        prevPts = info.presentationTimeUs;
                        frames++;
                        bytes += info.size;
                        if (units != null) {
                            if (bytes > MAX_ENCODED_BYTES) {
                                throw new IllegalStateException("Encoder output exceeded diagnostic buffer limit");
                            }
                            units.add(new AccessUnit(c.getOutputBuffer(i), info));
                        }
                    }
                    eos |= (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                } finally { c.releaseOutputBuffer(i, false); }
                if (eos) return;
            }
        }
    }
    private static void verifyDecodedFrames(String mime, Output output) throws Exception {
        if (output.format == null || !output.format.containsKey("csd-0")) {
            throw new IllegalStateException("Encoder format has no codec initialization data");
        }
        MediaFormat input = MediaFormat.createVideoFormat(mime, W, H);
        for (int i = 0; output.format.containsKey("csd-" + i); i++) {
            String key = "csd-" + i;
            input.setByteBuffer(key, output.format.getByteBuffer(key).duplicate());
        }

        MediaCodec decoder = MediaCodec.createDecoderByType(mime);
        boolean started = false;
        try {
            decoder.configure(input, null, null, 0);
            decoder.start();
            started = true;
            System.out.println("DECODER_RUNNING " + decoder.getName());
            Set<Long> timestamps = new HashSet<>();
            for (AccessUnit unit : output.units) {
                timestamps.add(unit.pts);
            }
            if (timestamps.size() != FRAME_COUNT) {
                throw new IllegalStateException("Unexpected encoder timestamp count");
            }
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            int nextUnit = 0;
            int frames = 0;
            boolean inputEos = false;
            boolean outputEos = false;
            long deadline = System.nanoTime() + 15000000000L;
            while (!outputEos && System.nanoTime() < deadline) {
                if (!inputEos) {
                    int index = decoder.dequeueInputBuffer(1000);
                    if (index >= 0) {
                        if (nextUnit < output.units.size()) {
                            AccessUnit unit = output.units.get(nextUnit++);
                            ByteBuffer buffer = decoder.getInputBuffer(index);
                            buffer.clear();
                            buffer.put(unit.data);
                            decoder.queueInputBuffer(index, 0, unit.data.length, unit.pts, 0);
                        } else {
                            decoder.queueInputBuffer(index, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            inputEos = true;
                        }
                    }
                }
                int index = decoder.dequeueOutputBuffer(info, 10000);
                if (index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat format = decoder.getOutputFormat();
                    if (format.getInteger(MediaFormat.KEY_WIDTH) != W ||
                            format.getInteger(MediaFormat.KEY_HEIGHT) != H) {
                        throw new IllegalStateException("Unexpected decoded dimensions: " + format);
                    }
                } else if (index >= 0) {
                    try {
                        if (info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                            if (!timestamps.remove(info.presentationTimeUs)) {
                                throw new IllegalStateException("Unmatched decoded timestamp: " + info.presentationTimeUs);
                            }
                            frames++;
                        }
                        outputEos = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                    } finally {
                        decoder.releaseOutputBuffer(index, false);
                    }
                }
            }
            System.out.println("DECODE_RESULT frames=" + frames + " eos=" + outputEos);
            if (!outputEos || frames != FRAME_COUNT || !timestamps.isEmpty()) {
                throw new IllegalStateException("Incomplete decoded output");
            }
        } finally {
            try { if (started) decoder.stop(); } finally { decoder.release(); }
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 1 || args.length > 2 ||
                !("avc".equals(args[0]) || "hevc".equals(args[0])) ||
                (args.length == 2 && !"--decode".equals(args[1]))) {
            throw new IllegalArgumentException("Use avc|hevc [--decode]");
        }
        String kind = args[0];
        boolean decode = args.length == 2;
        String mime = "video/" + kind;
        Output output = new Output(decode);
        String name = "c2.exynos." + ("avc".equals(kind) ? "h264" : "hevc") + ".encoder";
        MediaCodec codec = null;
        Surface input = null;
        EGLDisplay d = EGL14.EGL_NO_DISPLAY;
        EGLContext c = EGL14.EGL_NO_CONTEXT;
        EGLSurface s = EGL14.EGL_NO_SURFACE;
        boolean started = false;
        try {
            System.out.println("CREATE " + name);
            codec = MediaCodec.createByCodecName(name);
            MediaFormat f = MediaFormat.createVideoFormat(mime, W, H);
            f.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
            f.setInteger(MediaFormat.KEY_BIT_RATE, 1000000);
            f.setInteger(MediaFormat.KEY_FRAME_RATE, FPS);
            f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);
            codec.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            input = codec.createInputSurface();
            codec.start();
            started = true;
            System.out.println("ENCODER_RUNNING");
            d = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
            check(d != EGL14.EGL_NO_DISPLAY, "eglGetDisplay");
            check(EGL14.eglInitialize(d, new int[1], 0, new int[1], 0), "eglInitialize");
            int[] attr = {EGL14.EGL_RED_SIZE,8,EGL14.EGL_GREEN_SIZE,8,EGL14.EGL_BLUE_SIZE,8,
                EGL14.EGL_RENDERABLE_TYPE,EGL14.EGL_OPENGL_ES2_BIT,EGL14.EGL_SURFACE_TYPE,EGL14.EGL_WINDOW_BIT,
                RECORDABLE_ANDROID,1,EGL14.EGL_NONE};
            EGLConfig[] configs = new EGLConfig[1];
            int[] count = new int[1];
            check(EGL14.eglChooseConfig(d,attr,0,configs,0,1,count,0) && count[0]>0,"eglChooseConfig RECORDABLE");
            c = EGL14.eglCreateContext(d,configs[0],EGL14.EGL_NO_CONTEXT,
                new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION,2,EGL14.EGL_NONE},0);
            check(c != EGL14.EGL_NO_CONTEXT,"eglCreateContext");
            s = EGL14.eglCreateWindowSurface(d,configs[0],input,new int[]{EGL14.EGL_NONE},0);
            check(s != EGL14.EGL_NO_SURFACE,"eglCreateWindowSurface");
            System.out.println("WINDOW_SURFACE_OK");
            check(EGL14.eglMakeCurrent(d,s,s,c),"eglMakeCurrent");
            System.out.println("GL_RENDERER " + GLES20.glGetString(GLES20.GL_RENDERER));
            GLES20.glViewport(0,0,W,H);
            for (int i=0;i<FRAME_COUNT;i++) {
                output.drain(codec,0);
                GLES20.glClearColor(i/(FRAME_COUNT-1.0f),0.25f,1-i/(FRAME_COUNT-1.0f),1);
                GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
                if (GLES20.glGetError()!=GLES20.GL_NO_ERROR) throw new IllegalStateException("glClear");
                check(EGLExt.eglPresentationTimeANDROID(d,s,1000000000L+i*1000000000L/FPS),"eglPresentationTimeANDROID");
                check(EGL14.eglSwapBuffers(d,s),"eglSwapBuffers "+i);
                output.drain(codec,1000);
            }
            codec.signalEndOfInputStream();
            long deadline=System.nanoTime()+15000000000L;
            while (!output.eos && System.nanoTime()<deadline) output.drain(codec,100000);
            System.out.println("RESULT frames="+output.frames+" bytes="+output.bytes+" config="+output.config+" eos="+output.eos);
            if (!output.eos || output.frames!=FRAME_COUNT || output.bytes<=0) throw new IllegalStateException("Incomplete encoder output");
        } finally {
            if (d!=EGL14.EGL_NO_DISPLAY) {
                EGL14.eglMakeCurrent(d,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_CONTEXT);
                if (s!=EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(d,s);
                if (c!=EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(d,c);
                EGL14.eglTerminate(d);
            }
            EGL14.eglReleaseThread();
            if (codec!=null) {
                try { if (started) codec.stop(); } finally { codec.release(); }
            }
            if (input!=null) input.release();
        }
        if (decode) verifyDecodedFrames(mime, output);
        System.out.println("PASS " + kind + (decode ? " decoded" : ""));
    }
}

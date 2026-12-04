package com.dem.test;

import com.demo.struts.actions.ForwardToFlaskServlet;
import com.sun.net.httpserver.HttpServer;
import java.io.*;
import java.lang.reflect.Proxy;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import javax.servlet.http.*;

public final class ProxyRegressionTests {
    private static class TestProxy extends ForwardToFlaskServlet {
        final String endpoint;
        TestProxy(String endpoint) { this.endpoint = endpoint; }
        @Override protected String serviceUrl() throws javax.servlet.ServletException { return endpoint; }
        void get(BackendRegressionTests.HttpMocks mock) throws Exception { doGet(mock.request,mock.response); }
        void post(BackendRegressionTests.HttpMocks mock) throws Exception { doPost(mock.request,mock.response); }
        void get(HttpServletRequest request, HttpServletResponse response) throws Exception { doGet(request,response); }
        static void render(Reader reader, Writer writer, String context) throws IOException { streamHtml(reader,writer,context); }
    }
    private static void routeBoundaries() throws Exception {
        String fragment = "<form action=\"/pcoa_network_page\"><a href='/pcoa?run_id=abc'>α 🧬</a>"
            + "<a href=\"/pcoa_network_page?run_id=abc\">rerun</a></form>"
            + "<a href='/pcoa_network_page_extra'>keep</a>\"/pcoa/other\" 'https://example.test/pcoa'";
        for (String context : new String[]{"/wormexp", "", "/a$b"}) {
            String replacement = Matcher.quoteReplacement(context);
            for (int split = 0; split <= fragment.length(); split++) {
                String source = "x".repeat(8192 - split) + fragment;
                String expected = source.replaceAll("([\"'])/pcoa_network_page(?=[?\"'])", "$1" + replacement + "/pcoa_network_page")
                    .replaceAll("([\"'])/pcoa(?=[?\"'])", "$1" + replacement + "/pcoa");
                StringWriter output = new StringWriter();
                TestProxy.render(new StringReader(source), output, context);
                if (!expected.equals(output.toString())) throw new AssertionError("Route split " + split + " in context " + context);
            }
        }
        for (int chunkSize : new int[]{1, 2, 7, 19}) {
            Reader reader = new StringReader(fragment) {
                @Override public int read(char[] buffer, int offset, int length) throws IOException {
                    return super.read(buffer, offset, Math.min(length, chunkSize));
                }
            };
            StringWriter output = new StringWriter();
            TestProxy.render(reader, output, "/wormexp");
            assert output.toString().contains("action=\"/wormexp/pcoa_network_page\"");
            assert output.toString().contains("href='/wormexp/pcoa?run_id=abc'");
            assert output.toString().contains("α 🧬");
            assert output.toString().endsWith("'https://example.test/pcoa'");
        }
        AtomicBoolean stopped = new AtomicBoolean();
        PrintWriter disconnected = new PrintWriter(new Writer() {
            @Override public void write(char[] chars, int offset, int length) throws IOException { throw new IOException("disconnected"); }
            @Override public void flush() {}
            @Override public void close() {}
        });
        try { TestProxy.render(new StringReader("x".repeat(100000)), disconnected, "/wormexp"); }
        catch (IOException expected) { stopped.set(true); }
        assert stopped.get() : "Client disconnect must stop upstream reads";
    }

    /** Real HTTP response four times larger than the JVM heap; output is verified without retaining it. */
    public static void main(String[] args) throws Exception {
        routeBoundaries();
        String block = "x".repeat(8180) + "<a href='/pcoa_network_page?run_id=abc'>α 🧬</a>";
        String expectedBlock = block.replace("'/pcoa_network_page?", "'/wormexp/pcoa_network_page?");
        byte[] bytes = block.getBytes(StandardCharsets.UTF_8);
        int repetitions = (128 * 1024 * 1024 / bytes.length) + 1;
        long[] position = {0};
        Writer sink = new Writer() {
            @Override public void write(char[] chars, int offset, int length) {
                for (int index = offset; index < offset + length; index++) {
                    char expected = expectedBlock.charAt((int)(position[0] % expectedBlock.length()));
                    if (chars[index] != expected) throw new AssertionError("Corrupt response at character " + position[0]);
                    position[0]++;
                }
            }
            @Override public void flush() {}
            @Override public void close() {}
        };
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/pcoa_network_page", exchange -> {
            exchange.sendResponseHeaders(200, (long)bytes.length * repetitions);
            try (OutputStream output = exchange.getResponseBody()) {
                for (int index = 0; index < repetitions; index++) output.write(bytes);
            } finally { exchange.close(); }
        });
        server.start();
        try {
            HttpServletRequest request = (HttpServletRequest)Proxy.newProxyInstance(ProxyRegressionTests.class.getClassLoader(),new Class[]{HttpServletRequest.class},(object,method,arguments) -> {
                if (method.getName().equals("getContextPath")) return "/wormexp";
                return null;
            });
            HttpServletResponse response = (HttpServletResponse)Proxy.newProxyInstance(ProxyRegressionTests.class.getClassLoader(),new Class[]{HttpServletResponse.class},(object,method,arguments) -> {
                if (method.getName().equals("getWriter")) return new PrintWriter(sink);
                return null;
            });
            new TestProxy("http://127.0.0.1:" + server.getAddress().getPort() + "/pcoa_network_page").get(request, response);
            assert position[0] == (long)expectedBlock.length() * repetitions : "Truncated response";
            System.out.println("PASS: streamed " + ((long)bytes.length * repetitions) + " HTTP bytes with a "
                + Runtime.getRuntime().maxMemory() + "-byte heap; route boundaries, Unicode, and disconnects verified.");
        } finally { server.stop(0); }
    }
    public static void run() throws Exception {
        routeBoundaries();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        AtomicBoolean uploaded = new AtomicBoolean(), deleted = new AtomicBoolean();
        server.createContext("/pcoa_network_page", exchange -> {
            if (exchange.getRequestMethod().equals("POST")) {
                String body = new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8);
                uploaded.set(body.contains("name=\"excel_file\"") && body.contains("ResultsTable.tsv") && body.contains("Term\tFDR"));
                exchange.getResponseHeaders().add("Location", "/pcoa_network_page?run_id=abc");
                exchange.sendResponseHeaders(302,-1);
            } else {
                assert exchange.getRequestURI().getQuery().contains("network_frac_per_cluster=0.35");
                byte[] body = "<form action=\"/pcoa_network_page\"><a href='/pcoa_network_page?run_id=abc'>rerun</a></form>".getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200,body.length); exchange.getResponseBody().write(body);
            }
            exchange.close();
        });
        server.start();
        try {
            TestProxy proxy = new TestProxy("http://127.0.0.1:" + server.getAddress().getPort() + "/pcoa_network_page");
            BackendRegressionTests.HttpMocks post = new BackendRegressionTests.HttpMocks();
            post.part = (Part)Proxy.newProxyInstance(ProxyRegressionTests.class.getClassLoader(),new Class[]{Part.class},(object,method,args) -> {
                switch (method.getName()) {
                    case "getSize": return 20L;
                    case "getSubmittedFileName": return "ResultsTable.tsv";
                    case "getInputStream": return new ByteArrayInputStream("Term\tFDR\nabc\t0.01\n".getBytes(StandardCharsets.UTF_8));
                    case "delete": deleted.set(true); return null;
                    default: return null;
                }
            });
            proxy.post(post);
            assert post.status == 302 && uploaded.get() && deleted.get();
            assert "/wormexp/pcoa_network_page?run_id=abc".equals(post.headers.get("Location"));
            BackendRegressionTests.HttpMocks get = new BackendRegressionTests.HttpMocks();
            proxy.get(get);
            assert get.status == 200 && get.body.toString().contains("action=\"/wormexp/pcoa_network_page\"");
            assert get.body.toString().contains("href='/wormexp/pcoa_network_page?run_id=abc'");
            deleted.set(false);
            TestProxy badConfig = new TestProxy("unused") {
                @Override protected String serviceUrl() throws javax.servlet.ServletException {
                    throw new javax.servlet.ServletException("Missing configuration");
                }
            };
            try { badConfig.post(post); throw new AssertionError("Missing configuration accepted"); }
            catch (javax.servlet.ServletException expected) { assert deleted.get(); }
        } finally { server.stop(0); }
    }
}

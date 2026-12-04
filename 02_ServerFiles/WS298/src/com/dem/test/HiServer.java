package com.dem.test;

import java.rmi.registry.LocateRegistry;
import java.rmi.registry.Registry;

/** Reproducible replacement for the legacy JAR-only entry point. */
public final class HiServer {
    public static void main(String[] args) throws Exception {
        int port = Integer.parseInt(System.getProperty("wormexp.rmi.port", "1099"));
        Hi service = new Hi("WormExp");
        Registry registry = LocateRegistry.createRegistry(port);
        registry.rebind("A", service);
        System.out.println("WormExp RMI server ready on port " + port);
    }
}

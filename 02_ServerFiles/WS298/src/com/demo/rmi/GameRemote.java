package com.demo.rmi;

import java.rmi.Remote;
import java.rmi.RemoteException;
import java.util.HashMap;
import java.util.LinkedHashMap;

/**
 * This is the remote interface that defines the "contact card" for the RMI server.
 * The wormexp web application (the client) uses this to know what methods it can call.
 */
public interface GameRemote extends Remote {
    
    /**
     * This is the one method our InitialPlugin needs to see to compile correctly.
     * It must match the signature of the method being called: gameg.getTabs()
     * @return A LinkedHashMap containing the tab data.
     * @throws RemoteException if a connection error occurs.
     */
    LinkedHashMap<String, HashMap<String, Object>> getTabs() throws RemoteException;
    
}  

package com.dem.test;

import java.rmi.Remote;
import java.rmi.RemoteException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;

public interface WEInterface extends Remote {
  ArrayList<ArrayList<String>> check(List<String> paramList) throws RemoteException;
  
  ResultTable search(ArrayList<String> paramArrayList, ArrayList<ArrayList<String>> paramArrayList1, Boolean paramBoolean) throws RemoteException;
  
  ResultTable search(String paramString) throws RemoteException;
  
  LinkedHashMap<String, HashMap<String, Object>> getDataStatistics() throws RemoteException;
  
  LinkedHashMap<String, ResultTable> analysis(ArrayList<ArrayList<String>> paramArrayList, String[] paramArrayOfString, List<String> paramList) throws RemoteException;
}


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */
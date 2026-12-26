import React, { useState, useEffect, useRef } from 'react';
import { 
  MessageSquare, X, Send, Maximize2, ChevronLeft, Search, 
  UserCheck, Shield, Sparkles, Circle, Check, CheckCheck
} from 'lucide-react';
import { api } from '../services/api';

export default function QuickChatWidget({ 
  currentUser, 
  unreadCount = 0, 
  onRefreshUnread = () => {},
  onOpenFullChat = () => {}
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [activePartner, setActivePartner] = useState(null);
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all'); // 'all' | 'manager' | 'employee'
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const messagesEndRef = useRef(null);

  // Load conversations list whenever widget is opened
  useEffect(() => {
    if (isOpen && currentUser) {
      loadConversations();
    }
  }, [isOpen, currentUser?.id]);

  // Poll active conversation messages
  useEffect(() => {
    let interval;
    if (isOpen && activePartner) {
      loadMessages(activePartner.id);
      interval = setInterval(() => {
        loadMessages(activePartner.id, true);
      }, 3500);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [isOpen, activePartner?.id]);

  // Auto scroll to bottom
  useEffect(() => {
    if (activePartner && messages.length > 0) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, activePartner]);

  const loadConversations = async () => {
    try {
      setLoading(true);
      const data = await api.getChatConversations();
      setConversations(data || []);
    } catch (err) {
      console.error('Failed to load conversations:', err);
    } finally {
      setLoading(false);
    }
  };

  const loadMessages = async (partnerId, silent = false) => {
    try {
      if (!silent) setLoading(true);
      const data = await api.getChatMessages(partnerId);
      setMessages(data || []);
      onRefreshUnread();
    } catch (err) {
      console.error('Failed to load messages:', err);
    } finally {
      if (!silent) setLoading(false);
    }
  };

  const handleSelectPartner = (partner) => {
    setActivePartner(partner);
    loadMessages(partner.id);
  };

  const handleSendMessage = async (e) => {
    if (e) e.preventDefault();
    if (!inputText.trim() || !activePartner || sending) return;

    const content = inputText.trim();
    setInputText('');
    setSending(true);

    // Optimistic message
    const tempMsg = {
      id: 'temp-' + Date.now(),
      sender_id: currentUser.id,
      receiver_id: activePartner.id,
      content,
      created_at: new Date().toISOString(),
      is_read: false
    };
    setMessages((prev) => [...prev, tempMsg]);

    try {
      const realMsg = await api.sendMessage({
        receiver_id: activePartner.id,
        channel: 'direct',
        message: content,
        content: content
      });
      setMessages((prev) => prev.map((m) => (m.id === tempMsg.id ? realMsg : m)));
      loadConversations();
      onRefreshUnread();
    } catch (err) {
      console.error('Failed to send message:', err);
      // Remove failed optimistic msg
      setMessages((prev) => prev.filter((m) => m.id !== tempMsg.id));
    } finally {
      setSending(false);
    }
  };

  const filteredConversations = conversations.filter((conv) => {
    const user = conv.user;
    if (!user) return false;
    const matchesSearch = 
      user.full_name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      user.email?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      user.role?.toLowerCase().includes(searchQuery.toLowerCase());
    
    if (!matchesSearch) return false;
    if (roleFilter === 'manager') return user.role === 'manager';
    if (roleFilter === 'employee') return user.role === 'employee';
    return true;
  });

  if (!currentUser) return null;

  return (
    <div className="fixed bottom-5 right-5 z-40 select-none font-['Inter']">
      {/* Floating Trigger Pill */}
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="flex items-center gap-2.5 px-4 py-3 rounded-full bg-[#141518] hover:bg-black text-white shadow-2xl hover:shadow-pink-500/20 hover:scale-105 active:scale-95 transition-all border border-slate-700/60 cursor-pointer group"
          title="Open Direct Web Chat"
        >
          <div className="relative">
            <MessageSquare className="w-5 h-5 text-pink-400 group-hover:rotate-6 transition-transform" />
            {unreadCount > 0 && (
              <span className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-pink-500 text-white text-[9px] font-black flex items-center justify-center animate-pulse ring-2 ring-[#141518]">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </div>
          <span className="text-xs font-bold tracking-wide">Direct Chat</span>
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
        </button>
      )}

      {/* Floating Chat Drawer Window */}
      {isOpen && (
        <div className="w-[360px] sm:w-[400px] h-[520px] max-h-[85vh] bg-[#fbfaf7] rounded-3xl border border-[#e2ded4] shadow-2xl flex flex-col overflow-hidden animate-in fade-in slide-in-from-bottom-5 duration-200">
          
          {/* Header */}
          <div className="p-3.5 bg-[#141518] text-white flex items-center justify-between border-b border-slate-800">
            {activePartner ? (
              <div className="flex items-center gap-2.5 min-w-0">
                <button
                  onClick={() => {
                    setActivePartner(null);
                    loadConversations();
                  }}
                  className="p-1 rounded-xl hover:bg-white/10 text-slate-300 hover:text-white transition-colors"
                  title="Back to team directory"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <div className="relative shrink-0">
                  <img
                    src={activePartner.avatar_url || `https://api.dicebear.com/7.x/avataaars/svg?seed=${activePartner.email}`}
                    alt={activePartner.full_name}
                    className="w-8 h-8 rounded-full object-cover ring-1 ring-slate-600"
                  />
                  <span className="absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full bg-emerald-500 ring-2 ring-[#141518]" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold text-white truncate flex items-center gap-1.5">
                    <span>{activePartner.full_name}</span>
                    <span className={`text-[9px] uppercase font-bold px-1.5 py-0.2 rounded-full ${
                      activePartner.role === 'manager' 
                        ? 'bg-pink-500/20 text-pink-300 border border-pink-500/30'
                        : activePartner.role === 'admin'
                          ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                          : 'bg-blue-500/20 text-blue-300 border border-blue-500/30'
                    }`}>
                      {activePartner.role}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate">{activePartner.email}</div>
                </div>
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-xl bg-pink-500/20 text-pink-400">
                  <MessageSquare className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-xs font-bold text-white font-['Outfit']">Direct Web Messaging</h3>
                  <p className="text-[10px] text-slate-400">Chat with managers & teammates</p>
                </div>
              </div>
            )}

            <div className="flex items-center gap-1 shrink-0">
              <button
                onClick={() => {
                  setIsOpen(false);
                  onOpenFullChat();
                }}
                className="p-1.5 rounded-xl hover:bg-white/10 text-slate-400 hover:text-white transition-colors"
                title="Expand to full screen chat"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1.5 rounded-xl hover:bg-white/10 text-slate-400 hover:text-white transition-colors"
                title="Close chat drawer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Body Area */}
          {!activePartner ? (
            /* Contact / Conversations List */
            <div className="flex-1 flex flex-col min-h-0 bg-white">
              {/* Search & Filter */}
              <div className="p-3 border-b border-[#eeebe2] bg-[#fbfaf7] space-y-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search managers or team members..."
                    className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl bg-white border border-[#ded8cb] placeholder:text-slate-400 focus:outline-none focus:border-pink-500 transition-all"
                  />
                </div>

                <div className="flex items-center gap-1">
                  {[
                    { id: 'all', label: 'All' },
                    { id: 'manager', label: 'Managers' },
                    { id: 'employee', label: 'Employees' }
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      onClick={() => setRoleFilter(tab.id)}
                      className={`px-2.5 py-1 rounded-lg text-[10px] font-bold transition-all ${
                        roleFilter === tab.id
                          ? 'bg-[#141518] text-white'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* List */}
              <div className="flex-1 overflow-y-auto divide-y divide-slate-100 p-1">
                {loading && conversations.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-400">Loading contacts...</div>
                ) : filteredConversations.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-400">No matching contacts found.</div>
                ) : (
                  filteredConversations.map((conv) => {
                    const u = conv.user;
                    const hasUnread = conv.unread_count > 0;
                    return (
                      <button
                        key={u.id}
                        onClick={() => handleSelectPartner(u)}
                        className={`w-full p-2.5 rounded-2xl text-left transition-all flex items-center justify-between gap-2.5 hover:bg-[#f6f4ee] ${
                          hasUnread ? 'bg-pink-50/50' : ''
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="relative shrink-0">
                            <img
                              src={u.avatar_url || `https://api.dicebear.com/7.x/avataaars/svg?seed=${u.email}`}
                              alt={u.full_name}
                              className="w-9 h-9 rounded-2xl object-cover ring-1 ring-slate-200"
                            />
                            <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-500 ring-2 ring-white" />
                          </div>
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span className="text-xs font-bold text-slate-900 truncate">
                                {u.full_name}
                              </span>
                              <span className={`text-[9px] uppercase font-bold px-1.5 py-0.2 rounded-full ${
                                u.role === 'manager'
                                  ? 'bg-pink-100 text-pink-700'
                                  : u.role === 'admin'
                                    ? 'bg-red-100 text-red-700'
                                    : 'bg-blue-100 text-blue-700'
                              }`}>
                                {u.role}
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-500 truncate mt-0.5">
                              {conv.last_message ? conv.last_message.content : 'Click to send a direct message'}
                            </p>
                          </div>
                        </div>

                        {hasUnread && (
                          <span className="w-5 h-5 rounded-full bg-pink-500 text-white text-[10px] font-black flex items-center justify-center shrink-0 shadow-sm animate-pulse">
                            {conv.unread_count}
                          </span>
                        )}
                      </button>
                    );
                  })
                )}
              </div>
            </div>
          ) : (
            /* Active 1-on-1 Chat Stream */
            <div className="flex-1 flex flex-col min-h-0 bg-white">
              {/* Message Thread */}
              <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-[#fbfaf7]">
                {messages.length === 0 ? (
                  <div className="h-full flex flex-col items-center justify-center text-center p-6 space-y-2">
                    <div className="w-10 h-10 rounded-2xl bg-pink-100 text-pink-600 flex items-center justify-center">
                      <Sparkles className="w-5 h-5" />
                    </div>
                    <div className="text-xs font-bold text-slate-800">
                      Direct chat with {activePartner.full_name}
                    </div>
                    <p className="text-[11px] text-slate-500 max-w-xs">
                      Send a message directly via web to align on tasks, review code, or clear blockers.
                    </p>
                  </div>
                ) : (
                  messages.map((m) => {
                    const isMe = m.sender_id === currentUser.id;
                    const time = new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
                    return (
                      <div
                        key={m.id}
                        className={`flex flex-col ${isMe ? 'items-end' : 'items-start'}`}
                      >
                        <div
                          className={`max-w-[82%] px-3.5 py-2.5 rounded-2xl text-xs leading-relaxed shadow-xs ${
                            isMe
                              ? 'bg-[#141518] text-white rounded-br-xs'
                              : 'bg-white border border-[#e4ded3] text-slate-800 rounded-bl-xs'
                          }`}
                        >
                          <p className="whitespace-pre-wrap break-words">{m.message || m.content}</p>
                        </div>
                        <span className="text-[10px] text-slate-400 mt-1 px-1 flex items-center gap-1">
                          <span>{time}</span>
                          {isMe && (
                            <CheckCheck className={`w-3 h-3 ${m.is_read ? 'text-pink-500' : 'text-slate-400'}`} />
                          )}
                        </span>
                      </div>
                    );
                  })
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Message Composer */}
              <form
                onSubmit={handleSendMessage}
                className="p-2.5 bg-white border-t border-[#eeebe2] flex items-center gap-2"
              >
                <input
                  type="text"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder={`Message ${activePartner.full_name.split(' ')[0]}...`}
                  className="flex-1 px-3.5 py-2 rounded-2xl bg-[#f6f4ee] border border-transparent focus:border-pink-500 focus:bg-white text-xs text-slate-900 placeholder:text-slate-400 focus:outline-none transition-all"
                  autoFocus
                />
                <button
                  type="submit"
                  disabled={!inputText.trim() || sending}
                  className="p-2.5 rounded-2xl bg-pink-600 hover:bg-pink-500 disabled:opacity-40 text-white shadow-md transition-all shrink-0 cursor-pointer active:scale-95"
                  title="Send message (Enter)"
                >
                  <Send className="w-3.5 h-3.5" />
                </button>
              </form>
            </div>
          )}

        </div>
      )}
    </div>
  );
}

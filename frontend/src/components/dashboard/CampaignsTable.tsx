"use client";
import Link from "next/link";
import {useEffect,useState} from "react";
import {listCampaigns,type Campaign} from "@/lib/campaigns";
export function CampaignsTable(){const [items,setItems]=useState<Campaign[]|null>(null),[failed,setFailed]=useState(false);useEffect(()=>{let live=true;listCampaigns().then(d=>{if(live)setItems(d.items.slice(0,5));}).catch(()=>{if(live)setFailed(true);});return()=>{live=false;};},[]);return <section className="rounded-2xl border border-white/10 bg-[#101827] p-5 space-y-3"><div className="flex justify-between"><h3 className="font-semibold">Recent campaigns</h3><Link href="/campaigns" className="text-cyan-300 text-xs">View all</Link></div>{failed?<p>Campaigns unavailable.</p>:items===null?<p>Loading...</p>:items.length===0?<p>No campaign drafts yet.</p>:items.map(c=><div key={c.id} className="border-t border-white/10 pt-3 text-sm">{c.name}<p className="text-xs text-slate-400">{c.recipient_count} recipients · Draft</p></div>)}</section>;}

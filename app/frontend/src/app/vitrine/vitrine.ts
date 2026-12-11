import { Component, EventEmitter, Output, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

@Component({
  selector: 'app-vitrine',
  imports: [CommonModule, FormsModule],
  templateUrl: './vitrine.html', // <-- Mettre './vitrine.component.html' si le fichier porte ce nom
  styleUrl: './vitrine.css'    // <-- Mettre './vitrine.component.css' si le fichier porte ce nom
})
export class Vitrine { // <-- Mettre 'VitrineComponent' si c'était le nom d'origine
  private http = inject(HttpClient);
  private apiUrl = 'http://127.0.0';

  // Permet d'envoyer l'utilisateur connecté au composant principal (app.ts)
  @Output() connexionReussie = new EventEmitter<{ id_role: string; nom_role: string }>();

  modaleOuverte = false;
  identifiant = '';
  motDePasse = '';
  erreur = '';

  ouvrirModale(roleDemo?: string) {
    this.erreur = '';
    if (roleDemo === 'admin') {
      this.identifiant = 'admin';
      this.motDePasse = 'AdminSecu2026!';
    } else if (roleDemo === 'analyste') {
      this.identifiant = 'analyste';
      this.motDePasse = 'Analyste2026!';
    }
    this.modaleOuverte = true;
  }

  validerConnexion() {
    this.http.post<any>(`${this.apiUrl}/login/`, {
      identifiant: this.identifiant,
      mot_de_passe: this.motDePasse
    }).subscribe({
      next: (res) => {
        if (res.succes) {
          this.modaleOuverte = false;
          this.connexionReussie.emit({ id_role: res.id_role, nom_role: res.nom_role });
        }
      },
      error: (err) => {
        this.erreur = err.error?.message || 'Identifiant ou mot de passe incorrect.';
      }
    });
  }
}
